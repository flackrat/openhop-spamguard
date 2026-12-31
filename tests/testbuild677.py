# 6.77.0 assurance: a failure at each single file step of a save never loses the last good copy, forced and routine saves
# at the same moment, the experimental new-channel setting across restarts around its watch time, and the protection
# line never saying "Protected" when openHop or its rules can't be verified. Made-up names and bytes only.
import os, sys, time, json, logging, threading
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
now = time.time()
def mk(**o):
    return guard(mock(), floodguard=False, **o)
def reload(g):
    return sg.SpamGuard(dict(g.file_cfg))
def block(g, k):
    g.blocks[k] = {"kind": "text", "value": k, "created": now, "expires": now + 3600, "id": g._new_id(), "hits": 0, "source": "manual"}

# ---- a failure at each single file step of a save ----
real_replace, real_fsync, real_open = os.replace, os.fsync, os.open
def run_fail(step):
    g = mk(); block(g, "text:zzgood"); g._important = True; g._save_state(force=True); g._save_join()
    block(g, "text:zznew"); g._important = True
    calls = {"replace": 0, "fsync": 0}
    def rep(a, b, *x, **k):
        calls["replace"] += 1
        if step == "old_to_bak" and calls["replace"] == 1: raise OSError("injected: moving the old copy aside")
        if step == "new_into_place" and calls["replace"] == 2: raise OSError("injected: moving the new copy into place")
        return real_replace(a, b, *x, **k)
    def fs(fd):
        calls["fsync"] += 1
        if step == "fsync_file" and calls["fsync"] == 1: raise OSError("injected: the card refused the flush")
        return real_fsync(fd)
    os.replace, os.fsync = rep, fs
    try:
        g._last_save = 0; g._save_state(force=True); g._save_join()
    finally:
        os.replace, os.fsync = real_replace, real_fsync
    path = g.cfg["state_file"]
    left = [f for f in os.listdir(os.path.dirname(path)) if f.endswith(".tmp")]
    g2 = reload(g)
    return g, g2, left
for step in ("fsync_file", "old_to_bak", "new_into_place"):
    g, g2, left = run_fail(step)
    check("text:zzgood" in g2.blocks, f"{step}: after a restart the last good state is still there")
    check(not left, f"{step}: no half-written file is left behind: {left}")
    check(g._last_save == 0 or g._important, f"{step}: the failure is not mistaken for a save, so it is tried again")
    g._save_state(force=True); g._save_join()
    check(g._important, f"{step}: asking again straight away waits out the short pause, and the change stays marked as unsaved")
    g._save_failed_at = 0   # the pause is over
    g._save_state(force=True); g._save_join()
    g3 = reload(g)
    check("text:zznew" in g3.blocks, f"{step}: the next save after the failure succeeds and keeps the new change")
# power cut between the two renames: the main file is gone, only the .bak is left
g = mk(); block(g, "text:zzgood"); g._important = True; g._save_state(force=True); g._save_join()
path = g.cfg["state_file"]; real_replace(path + ".gz", path + ".gz.bak")
g2 = reload(g)
check("text:zzgood" in g2.blocks, "main copy missing, only the backup left: it is read")
check(any(a.get("step") == "recovery" for a in g2.save_audit), "and the recovery is on the save history")
# the main copy cut short (power loss mid-write on a card that reordered writes)
g = mk(); block(g, "text:zzone"); g._important = True; g._save_state(force=True); g._save_join()
block(g, "text:zztwo"); g._important = True; g._last_save = 0; g._save_state(force=True); g._save_join()
path = g.cfg["state_file"]; raw = open(path + ".gz", "rb").read(); open(path + ".gz", "wb").write(raw[: len(raw) // 2])
g2 = reload(g)
check("text:zzone" in g2.blocks, "a cut-short main copy: the last good copy is used")
check(getattr(g2, "_restored_from_backup", False), "and it says so")

# ---- forced and routine saves at the same moment ----
g = mk(); g._save_state(force=True); g._save_join()
seqs = []; lk = threading.Lock(); orig = g._write_state
def spy(path, raw, digest, parts, important, t, prev, seq, wait=None):
    with lk: seqs.append(seq)
    time.sleep(0.02)
    return orig(path, raw, digest, parts, important, t, prev, seq, wait)
g._write_state = spy
errs = []
def forced(i):
    try:
        for j in range(8):
            block(g, f"text:zzf{i}-{j}"); g._important = True; g._save_state(force=True)
    except Exception as e: errs.append(e)
def routine(i):
    try:
        for j in range(8):
            block(g, f"text:zzr{i}-{j}"); g._last_save = 0; g._save_state()
    except Exception as e: errs.append(e)
ths = [threading.Thread(target=forced, args=(i,)) for i in range(3)] + [threading.Thread(target=routine, args=(i,)) for i in range(3)]
for t in ths: t.start()
for t in ths: t.join(60)
g._save_join(); g._last_save = 0; g._save_state(force=True); g._save_join()
check(not errs, f"no exception in any thread: {errs[:1]}")
check(len(seqs) == len(set(seqs)), "no two writers shared a save number")
st = read_state(g.cfg["state_file"])
check({f"text:zzf{i}-{j}" for i in range(3) for j in range(8)} | {f"text:zzr{i}-{j}" for i in range(3) for j in range(8)} <= set(st["blocks"]), "every change from forced and routine callers is on the card")
check(not [f for f in os.listdir(os.path.dirname(g.cfg["state_file"])) if f.endswith(".tmp")], "no temp files left")

# ---- the experimental new-channel setting across restarts around 72 hours ----
def setauto(g, v):
    g.file_cfg["auto_protect_channels"] = v; g.cfg["auto_protect_channels"] = v
def tick(g, hours=0.0, wall=None):
    real = time.monotonic; cur = [real()]
    time.monotonic = lambda: cur[0]
    try:
        g._auto_mono = cur[0]
        for _ in range(int(hours * 12)):
            cur[0] += 300; g._auto_chan_tick(wall or time.time())
        if not int(hours * 12): g._auto_chan_tick(wall or time.time())
    finally:
        time.monotonic = real
def found(g, name, msgs=40, names=8):
    g.chan_heard[f"n:{name}"] = {"name": name, "hash": sg.channel_hash_byte(sg.hashtag_secret(name)), "first": now - 3600, "last": now,
                                 "days": {time.strftime("%Y-%m-%d"): [msgs, names, []]}}
    g.chan_who[name] = {f"ZzPerson{i}": [now - 3000, 3, now - 100] for i in range(names)}
def fresh_watch(name="#zzedge"):
    g = mk(); setauto(g, True); tick(g); found(g, name); tick(g)
    return g
def restart(g):
    g._save_state(force=True); g._save_join()
    g2 = reload(g); setauto(g2, True); g2.chan_heard.update(g.chan_heard); g2.chan_who.update(g.chan_who)
    return g2
g = fresh_watch(); tick(g, 71.9)
g2 = restart(g)
check(g2.auto_chan["#zzedge"]["state"] == "watch" and g2.auto_chan["#zzedge"]["watched_s"] > 71.8 * 3600, "restart just before 72 h: still watching with the time kept")
tick(g2); check(g2.auto_chan["#zzedge"]["state"] == "watch", "the first check after that restart adds nothing")
tick(g2, 0.3)
check(g2.auto_chan["#zzedge"]["state"] == "on" and "#zzedge" not in g2.watch_channels, "then it switches on once the 72 hours are really over")
g3 = restart(g2)
check(g3.auto_chan["#zzedge"]["state"] == "on" and "#zzedge" not in g3.watch_channels and g3.auto_chan["#zzedge"]["on_at"], "restart just after it switched on: still on, with when")
g4 = fresh_watch("#zzedge2"); tick(g4, 71.9); g4._save_failures = 2
tick(g4, 0.3)
check(g4.auto_chan["#zzedge2"]["state"] == "watch" and "#zzedge2" in g4.watch_channels, "at the threshold with failing saves it stays counting only")
g5 = restart(g4)
check("#zzedge2" in g5.watch_channels and g5.auto_chan["#zzedge2"]["state"] == "watch", "and a restart then keeps it counting only")
g6 = fresh_watch("#zzedge3"); tick(g6, 71.9)
g6.action("channel_blocking", {"name": "#zzedge3", "mode": "full"})
g7 = restart(g6); tick(g7, 0.5)
check(g7.auto_chan["#zzedge3"]["state"] in ("off",) or "#zzedge3" not in g7.auto_chan_base - set() and g7.auto_chan["#zzedge3"]["state"] != "on", "a hand change just before the threshold and a restart: never switched on by itself")
check("#zzedge3" not in g7.watch_channels, "and the hand-set protection stays")
g8 = fresh_watch("#zzedge4"); tick(g8, 40); w = g8.auto_chan["#zzedge4"]["watched_s"]
g8b = restart(g8); setauto(g8b, False); tick(g8b, 50)
check(g8b.auto_chan["#zzedge4"]["watched_s"] == w and "#zzedge4" in g8b.watch_channels, "switched off across a restart: the watch stands still and nothing is blocked")
g8c = restart(g8b); setauto(g8c, True); tick(g8c); tick(g8c, 33)
check(g8c.auto_chan["#zzedge4"]["state"] == "on", "switched on again, it carries on from where it was, not from the start")

# ---- the protection line never says Protected when it can't be verified ----
def prot(g, **o):
    g.loop_beat = time.time()
    for k, v in o.items(): setattr(g, k, v)
    svc = {"openhop_ok": o.pop("_oh", True)}
    return g.protection(svc)
g = mk(); g.cfg["mode"] = "protect"; g.cfg["paused"] = False
good = g.protection({"openhop_ok": True}) if False else None
g.loop_beat = time.time(); g.rules_expected = g.rules_seen = 3; g.rules_confirmed = time.time(); g.oh_mode_now = lambda: "forward"
p = g.protection({"openhop_ok": True})
check(p["state"] == "ok" and p["line"] == "Protected", f"everything verified: Protected ({p['state']})")
p = g.protection({"openhop_ok": False})
check(p["state"] == "bad" and "Not protected" in p["line"], "openHop not answering: Not protected")
g.openhop_down_since = time.time() - 300
p = g.protection({"openhop_ok": True})
check(p["state"] == "bad", "openHop answering again but down for over two minutes counts as not verified")
g.openhop_down_since = None
g.rules_seen = 1
p = g.protection({"openhop_ok": True})
check(p["state"] == "partly" and "Protected" in p["line"] and p["state"] != "ok", "a partial rule update: only partly protected")
g.rules_seen = 3; g.rules_confirmed = time.time() - sg.RULES_CONFIRM_DUE - 5
p = g.protection({"openhop_ok": True})
check(p["state"] == "partly", "rules not confirmed lately: only partly protected")
g.rules_confirmed = None
p = g.protection({"openhop_ok": True})
check(p["state"] != "ok", "rules never confirmed since the restart: not shown as fully protected")
g.rules_confirmed = time.time(); g.rules_seen = None
p = g.protection({"openhop_ok": True})
check(p["state"] != "ok", "rule count unknown: not shown as fully protected")
g.rules_seen = 3; g.loop_beat = time.time() - 3600
p = g.protection({"openhop_ok": True})
check(p["state"] == "bad", "checking stopped: Not protected")
g.loop_beat = time.time(); g.engine_off = True
check(g.protection({"openhop_ok": True})["state"] == "bad", "rule engine switched off: Not protected")
g.engine_off = False; g.oh_mode_now = lambda: "monitor"
check(g.protection({"openhop_ok": True})["state"] == "idle", "openHop not repeating: says so instead of Protected")

# ---- changed lately: a note only, never a hold, never a change of trust ----
g = mk(); t0 = time.time()
g.known["ZzRegular"] = [t0 - 40 * 86400, t0 - 1000, 60]
for i in range(30):
    e = sg.Event(t0 - 3000 + i, ["aa"], "ZzRegular", "hello %d" % i, "Public"); g.events.append(e)
g.known["ZzRegular"][2] = 90
g.known["ZzSteady"] = [t0 - 40 * 86400, t0 - 100, 400]
for i in range(11):
    g.events.append(sg.Event(t0 - 2000 + i, ["aa"], "ZzSteady", "morning %d" % i, "Public"))
c = g._changes(t0)
check("ZzRegular" in c and c["ZzRegular"][0]["kind"] == "busier" and c["ZzRegular"][0]["last_day"] == 30, "a known name much busier than its own usual is noted: %s" % c.get("ZzRegular"))
check("ZzSteady" not in c, "one who is busy every day is not")
before = (dict(g.blocks), dict(g.known), set(g.allow_senders))
g._changes(t0)
check((dict(g.blocks), dict(g.known), set(g.allow_senders)) == before, "looking at changes alters no hold, trust or record")
check(g.is_known("ZzRegular"), "and the name is still known")
g.action("dismiss_change", {"name": "ZzRegular"})
check("ZzRegular" not in g._changes(time.time()), "hiding the note hides it")
check(len([e for e in g.events if e.sender == "ZzRegular"]) == 30, "but the messages are still counted")
c2 = g._changes(time.time() + 2 * 86400)
check("ZzRegular" not in c2 or c2["ZzRegular"][0]["last_day"] != 30, "a day or two later it is judged afresh")
# back after a long quiet
g = mk(); g.cfg["mode"] = "protect"
g.known["ZzAway"] = [t0 - 60 * 86400, t0 - 30 * 86400, 80]
check(g.is_known("ZzAway"), "a name known before the quiet")
e = sg.Event(t0, ["aa"], "ZzAway", "I am back after a while, hello all", "Public"); e.packet = "pkzz1"
g.learn_sender(e, False)
check(g.back_after.get("ZzAway", [0, 0])[1] == 30, "coming back after 30 quiet days is noted: %s" % g.back_after.get("ZzAway"))
check("ZzAway" in g._changes(t0) and g._changes(t0)["ZzAway"][0]["kind"] == "back", "and shows as a change")
g2 = reload(g)
check(isinstance(g2.back_after, dict) and isinstance(g2.change_dismissed, dict), "the notes are saved and read back")
st = {"back_after": {"ZzX": [time.time(), 20], "bad": "no", "ZzY": ["x", 1]}, "change_dismissed": {"ZzX": time.time(), "ZzZ": "no"}}
g3 = mk(); g3._apply_state(dict(read_state(g3.cfg["state_file"] + ".gz") if os.path.exists(g3.cfg["state_file"] + ".gz") else {}, **st))
check(list(g3.back_after) == ["ZzX"] and list(g3.change_dismissed) == ["ZzX"], "damaged records are dropped, good ones kept")
# the campaign timeline: observed facts only
cc = {"events": [sg.Event(t0 + i * 20, ["aa"], "ZzS%d" % (i % 7), "buy zz", "Public") for i in range(30)]}
tl = sg.SpamGuard._campaign_timeline(cc)
check(tl and tl["names"] == 7 and tl["names_first_hour"] == 7 and tl["busiest_minute"] >= 3 and tl["last"] > tl["first"], "campaign timeline holds counts and times only: %s" % tl)
check(sg.SpamGuard._campaign_timeline({"events": cc["events"][:1]}) is None, "a single message has no timeline")
check(set(tl) == {"first", "last", "busiest_minute", "names", "names_first_hour", "first_stopped_after_s", "stopped"}, "and no text, names or routes")

# ---- Health says how many experimental settings are on and how many are off ----
g = mk(); stt = g.status()
tot = stt["experimental_total"]; on = len(stt["experimental_on"])
check(tot == sum(1 for m in sg.SETTINGS_META if m.get("group") == "Experimental" and m["key"] != "show_experimental") and tot >= on and tot > 5, "the status gives the number of experimental settings: %d, %d on" % (tot, on))
g.cfg["newcomer_relief"] = not g.cfg.get("newcomer_relief")
check(abs(len(g.status()["experimental_on"]) - on) == 1 and g.status()["experimental_total"] == tot, "switching one changes the on count by one and never the total")

# ---- FloodGuard: busier than usual for this hour of the week (reading only) ----
g = mk(); g.cfg["floodguard"] = True
base_t = time.mktime(time.strptime("2026-11-02 10:00:00", "%Y-%m-%d %H:%M:%S"))   # a Monday, 10:00 local
def hour_with(g, t, busy, flood=False):
    if flood: g.fg["limit"] = 5
    g._fg_week_note(t + 60, busy); g._fg_week_note(t + 1800, busy)
    g.fg["limit"] = None
    g._fg_week_note(t + 3601, 0.0)   # the next hour begins: the one before is finished
for w in range(4):
    hour_with(g, base_t + w * 7 * 86400, 4.0 + w)          # four ordinary Mondays at ten: 4, 5, 6, 7
g._fg_week_note(base_t + 4 * 7 * 86400 + 5, 1.0)           # roll the last one over
slot = str(0 * 24 + 10)
check(len(g.fg_week["slots"].get(slot, [])) == 4, "four ordinary hours were kept for that hour of the week: %s" % g.fg_week["slots"].get(slot))
now2 = base_t + 4 * 7 * 86400 + 600
g._fg_week_note(now2, 20.0)
b = g.fg_baseline(now2)
check(b["state"] == "busier" and b["usual"] == 5.5 and b["samples"] == 4, "20 against a usual of 5.5: busier than usual: %s" % (b,))
g.fg_week["cur"] = [int(now2 // 3600 * 3600), 5.0, False]
check(g.fg_baseline(now2)["state"] == "usual", "5% is usual")
g.fg_week["cur"] = [int(now2 // 3600 * 3600), 1.0, False]
check(g.fg_baseline(now2)["state"] == "quieter", "1% is quieter")
# flood hours never teach what usual is
g2 = mk(); g2.cfg["floodguard"] = True
for w in range(6):
    hour_with(g2, base_t + w * 7 * 86400, 40.0, flood=True)
g2._fg_week_note(base_t + 6 * 7 * 86400 + 5, 1.0)
check(not g2.fg_week["slots"].get(slot), "hours with a flood are never kept")
# too little data says so
g3 = mk(); g3.cfg["floodguard"] = True
hour_with(g3, base_t, 6.0); g3._fg_week_note(base_t + 7 * 86400, 6.0)
g3._fg_week_note(base_t + 7 * 86400 + 30, 30.0)
check(g3.fg_baseline(base_t + 7 * 86400 + 30)["state"] == "not_enough" and g3.fg_baseline(base_t + 7 * 86400 + 30)["usual"] is None, "with fewer than three ordinary hours it says there is not enough")
# bounded, saved, damaged records ignored, and nothing else changes
g4 = mk()
for w in range(12):
    hour_with(g4, base_t + w * 7 * 86400, 3.0 + w)
g4._fg_week_note(base_t + 12 * 7 * 86400 + 5, 1.0)
check(len(g4.fg_week["slots"][slot]) == g4.FG_WEEK_KEEP, "no more than six weeks are kept per hour")
g4._important = True; g4._save_state(force=True); g4._save_join()
g5 = reload(g4)
check(g5.fg_week["slots"].get(slot) == g4.fg_week["slots"][slot], "saved and read back")
g6 = mk(); g6._apply_state({"fg_week": {"slots": {"5": [1, 2, "x"], "999": [1], "7": "no", "8": [3, 4, 5]}}})
check(list(g6.fg_week["slots"]) == ["8"], "damaged records are ignored: %s" % list(g6.fg_week["slots"]))
g7 = mk(); g7.fg_week = "bad"; g7._fg_week_note(time.time(), 5.0)
check(isinstance(g7.fg_week, dict), "a broken record is started again, never an exception")
lim = g.fg.get("limit"); lvl = g.cfg.get("flood_busy_percent")
g.fg_baseline(); g.fg_status()
check(g.fg.get("limit") == lim and g.cfg.get("flood_busy_percent") == lvl, "reading it changes no FloodGuard setting or limit")
check("baseline" in g.fg_status() and g.fg_status()["baseline"]["state"] in ("busier", "usual", "quieter", "not_enough"), "the FloodGuard status carries it")

# ---- misleading route data: weak, repeated or conflicting evidence never turns into a confirmed place ----
gm = mk()
def ent(kind="id", exact=10, d7=10, others=0, unl=0, code="B6", check_=None):
    return {"kind": kind, "exact": exact, "d7": d7, "code": code, "shared": {"others": others, "unlocated": unl}, "code_check": check_ or {}}
three = {"verdict": "next", "names": ["Hill A", "Hill B", "Hill C"], "next_to": [{"name": n, "confirmed": False} for n in ("Hill A", "Hill B", "Hill C")], "same": 3}
gm.code_check = lambda code, secs: three
states = {gm.attribution(ent(others=2), ["27"])["state"] for _ in range(60)}
check(states == {"ambiguous"}, "sixty more looks at the same shared-code evidence never make it more certain: %s" % states)
more = {"verdict": "next", "names": ["Hill A", "Hill B"], "next_to": [{"name": "Hill A", "confirmed": False}, {"name": "Hill B", "confirmed": False}], "same": 2}
gm.code_check = lambda code, secs: more
check(gm.attribution(ent(others=1), ["27", "3F", "A0"])["state"] != "confirmed", "more repeaters on the route do not confirm a code two repeaters use")
conflict = {"verdict": "next", "names": ["Hill A"], "next_to": [{"name": "Hill B", "confirmed": False}], "same": 1, "next_keys": ["BB01"]}
gm.code_check = lambda code, secs: conflict
r = gm.attribution(dict(ent(others=0), key="AA01"), ["27"])
check(r["state"] == "unresolved", "an entry whose repeater disagrees with the one seen next to the route stays unresolved: %s" % r["state"])
gm.code_check = lambda code, secs: {"verdict": "unlisted", "names": ["Hill A"], "next_to": [], "same": 1}
check(gm.attribution(ent(others=0), ["27"])["state"] == "unresolved", "an advert that was never heard next to the route proves nothing")
check(gm.attribution(ent(kind="area"), None)["state"] == "unresolved", "an area is never a repeater")
before = (dict(gm.blocks), dict(gm.known))
gm.attribution(ent(others=2), ["27"])
check((dict(gm.blocks), dict(gm.known)) == before, "looking at a place alters no block or record")

# ---- FloodGuard: what other levels would have done (hourly, reading only) ----
g = mk(); g.cfg["floodguard"] = True; t0 = time.time() // 3600 * 3600
for i, (bz, fcl, fcu, fc) in enumerate([(4, 0, 0, 0), (9, 5, 1, 6), (12, 20, 0, 20), (18, 30, 2, 32), (35, 50, 0, 50), (14, 10, 0, 14)]):
    g.hist[str(int(t0 - (i + 1) * 3600))] = {"m": 10, "c": 0, "x": 0, "g": 0, "a": 0.0, "h": {}, "bz": bz, "fcl": fcl, "fcu": fcu, "fca": 0, "fc": fc}
tb = g.fg_level_table(t0)
rows = {r["level"]: r for r in tb["rows"]}
check(tb["hours"] == 6 and 15 in rows and rows[15]["current"], "six recorded hours and the current level marked: %s" % [r["level"] for r in tb["rows"]])
check(rows[10]["hours_over"] == 4 and rows[20]["hours_over"] == 1 and rows[40]["hours_over"] == 0, "hours at or over each level: %s" % {k: v["hours_over"] for k, v in rows.items()})
check(rows[20]["busy_stops_in_left_alone_hours"] == 5 + 20 + 30 + 10 and rows[20]["other_stops_in_left_alone_hours"] == 1 + 0 + 2 + 0, "stops in hours a higher level would have left alone, busy limit and others apart: %s" % rows[20])
check(rows[20]["unknown_in_left_alone_hours"] == 4, "an hour recorded before the split counts as unknown, not as the busy limit: %s" % rows[20]["unknown_in_left_alone_hours"])
check(rows[5]["busy_stops_in_left_alone_hours"] == 0, "a level at or below every hour leaves nothing alone")
lim, lvl = g.fg.get("limit"), g.cfg.get("flood_busy_percent")
g.fg_level_table(); g.fg_status()
check(g.fg.get("limit") == lim and g.cfg.get("flood_busy_percent") == lvl, "reading it changes no FloodGuard setting or limit")
check(g.fg_status()["levels"]["hours"] == 6 and mk().fg_status()["levels"] is None, "carried in the status when FloodGuard is on, and absent when it is off")

# ---- how long until the first message of a campaign was stopped ----
evs = [sg.Event(t0 + i * 30, ["aa"], "ZzS%d" % (i % 4), "buy zz", "Public") for i in range(20)]
for e in evs[6:]: e.matched = "text:zz"
tl = sg.SpamGuard._campaign_timeline({"events": evs})
check(tl["first_stopped_after_s"] == 180 and tl["stopped"] == 14, "first stopped three minutes in, fourteen stopped: %s" % tl)
check(sg.SpamGuard._campaign_timeline({"events": evs[:6]})["first_stopped_after_s"] is None, "none stopped: no delay is claimed")
check(set(tl) == {"first", "last", "busiest_minute", "names", "names_first_hour", "first_stopped_after_s", "stopped"}, "still counts and times only")

# ---- reputation as five separate lines, never a total ----
g = mk(); t1 = time.time()
g.known["ZzOld"] = [t1 - 90 * 86400, t1 - 100, 200]
d = g.reputation_dims("ZzOld", g.known["ZzOld"], t1, ["aa", "bb"], False, [2, 0, 0.0], {"msgs": 10, "copies": 0, "offender": False})
check([x["dim"] for x in d] == ["Familiarity", "Behaviour", "Your trust", "Route familiarity", "History"], "five named lines")
check(d[0]["label"] == "settled" and d[1]["label"] == "nothing held" and d[2]["label"] == "marked by you" and d[3]["label"] == "usual ways in", "labels in words: %s" % [x["label"] for x in d])
check(not any(isinstance(x.get("label"), (int, float)) for x in d) and "score" not in json.dumps(d).lower() and "total" not in json.dumps(d).lower(), "no number stands in for a total")
g.known["ZzNew"] = [t1 - 3600, t1 - 60, 2]
d2 = g.reputation_dims("ZzNew", g.known["ZzNew"], t1, [], True, None, {"msgs": 0, "copies": 0, "offender": False})
check(d2[0]["label"] == "new" and d2[1]["label"] == "little on record" and d2[3]["label"] == "heard by a way in it rarely uses", "a new name says little is on record: %s" % [x["label"] for x in d2])
rows = g.people({"show": "all"})["rows"]
check(rows and all("dims" in r and len(r["dims"]) == 5 for r in rows), "every People row carries the five lines")
b4 = (dict(g.blocks), dict(g.allow_senders), g.warmth("ZzOld", "known", t1)["score"])
g.reputation_dims("ZzOld", g.known["ZzOld"], t1, [], False, None, None)
check((dict(g.blocks), dict(g.allow_senders), g.warmth("ZzOld", "known", t1)["score"]) == b4, "they change no hold, trust or the old bar")
print(f"testbuild677: {ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
