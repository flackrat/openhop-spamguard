# 6.76.0: asking for a save is one step (never the same save number twice, a change made during a slow save is kept
# without any timer being reset by hand), failed saves keep the last good copy through repeated failures, a short
# save and recovery story, rule-write failures counted by the last day, the cap on messages in memory counted,
# new-name advice that says how much to lean on it, and the details behind a channel row (one that can't be read and
# one that is read). Made-up names and bytes only.
import os, sys, time, json, logging, threading, gzip, random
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

# ---- asking for a save: many callers at once never share a save number or start two writers ----
g = mk(); g._save_state(force=True); g._save_join()
real_comp = gzip.compress
seqs = []; lk = threading.Lock()
orig_write = g._write_state
def spy(path, raw, digest, parts, important, t, prev, seq, wait=None):
    with lk: seqs.append(seq)
    return orig_write(path, raw, digest, parts, important, t, prev, seq, wait)
g._write_state = spy
def hammer(i):
    for j in range(6):
        block(g, f"text:zz{i}-{j}"); g._important = True
        g._save_state(force=(j % 2 == 0))
ths = [threading.Thread(target=hammer, args=(i,)) for i in range(6)]
for t in ths: t.start()
for t in ths: t.join(30)
g._save_join()
check(len(seqs) == len(set(seqs)), "no two saves took the same number: %d saves" % len(seqs))
g._last_save = 0; g._save_state(force=True)
st = read_state(g.cfg["state_file"])
want = {f"text:zz{i}-{j}" for i in range(6) for j in range(6)}
check(want <= set(st["blocks"]), "after changes from six threads the card holds all of them")
check(g._written_seq == max(seqs + [g._written_seq]), "the newest save number is the one on the card")

# ---- a change made during a slow save is kept by the normal checking, with no timer reset by hand ----
g = mk(); g._save_state(force=True); g._save_join()
gate = threading.Event(); entered = threading.Event()
def slow(raw, *a, **k):
    entered.set(); gate.wait(20); return real_comp(raw, *a, **k)
block(g, "text:first"); g._important = True; g._last_save = 0
gzip.compress = slow
try:
    g._save_state()
    check(entered.wait(5), "a slow write is under way")
    block(g, "text:urgent1"); g._important = True
    g._save_state(force=True)                       # an urgent change while the card is busy: put off, not lost
    block(g, "text:urgent2"); g._important = True
    g._save_state(force=True)
    check(g._important, "both urgent changes stay waiting")
finally:
    gate.set(); gzip.compress = real_comp
g._save_join()
g.SAVE_URGENT_GAP = 0.3                              # the loop's own rule, with a short gap so the test is quick; no timer is reset
t_end = time.time() + 6
while g._important and time.time() < t_end:
    g._save_state(force=g._important and time.time() - g._last_save >= g.SAVE_URGENT_GAP)   # exactly what the checking loop calls
    g._save_join()
    time.sleep(0.1)
check(not g._important, "the checking loop wrote the waiting change by itself")
st = read_state(g.cfg["state_file"])
check({"text:first", "text:urgent1", "text:urgent2"} <= set(st["blocks"]), "the urgent changes reach the card through the normal loop")
g2 = reload(g)
check("text:urgent1" in g2.blocks and "text:urgent2" in g2.blocks, "and they survive a restart")

# ---- repeated failures keep the last good copy, and recovery follows ----
g = mk(); block(g, "text:good"); g._save_state(force=True); g._save_join()
path = g.cfg["state_file"] + ".gz"
good = open(path, "rb").read()
real_replace = os.replace
def broken(a, b):
    if str(b) == path: raise OSError(30, "Read-only file system")
    return real_replace(a, b)
os.replace = broken
try:
    for i in range(4):
        block(g, f"text:lost{i}"); g._important = True; g._last_save = 0; g._save_failed_at = 0
        g._save_state(force=True)
finally:
    os.replace = real_replace
check(g._save_failures >= 4, "repeated failed writes are counted: %s" % g._save_failures)
cur = read_state(g.cfg["state_file"])
check("text:good" in cur["blocks"] and "text:lost3" not in cur["blocks"], "the last good copy is still the one on the card")
check(not [f for f in os.listdir(os.path.dirname(path)) if f.endswith(".tmp")], "no temporary files left behind")
g._last_save = 0; g._save_failed_at = 0; g._save_state(force=True)
check(g._save_failures == 0 and "text:lost3" in read_state(g.cfg["state_file"])["blocks"], "once the card works again the latest state is written")
# disk full while compressing
def full(*a, **k): raise OSError(28, "No space left on device")
g._last_save = 0; g._save_failed_at = 0; block(g, "text:afterfull"); g._important = True
gzip.compress = full
try: g._save_state(force=True)
finally: gzip.compress = real_comp
check(g._save_failures == 1 and "text:afterfull" not in read_state(g.cfg["state_file"])["blocks"], "a full disk is a failed save that keeps the old copy")
check(g._important, "and the change is still waiting to be saved")

# ---- the save story ----
steps = [a["step"] for a in g.save_audit]
check("requested" in steps and "started" in steps and "completed" in steps and "failed" in steps, "the save story has request, start, finish and failure: %s" % sorted(set(steps)))
check(all(set(a) == {"t", "step", "seq", "outcome"} for a in g.save_audit), "each line has only a time, a step, a number and an outcome")
check(len(g.save_audit) <= 40, "the story is bounded")
for i in range(100): g._audit("requested", i, "x")
check(len(g.save_audit) == 40, "and stays at its limit")
h = g.health()
check("save_audit" in h and "saves_deferred" in h, "Health carries it")
dg = json.dumps(g.diagnostics())
check("text:good" not in dg and "zz1" not in dg, "the diagnostics file holds no rule text")
g3 = reload(g)
check(any(a["step"] == "recovery" for a in g3.save_audit), "a restart records where its state came from")
# damaged main copy
with open(path, "wb") as f: f.write(b"not a gzip")
g4 = reload(g)
rec = [a for a in g4.save_audit if a["step"] == "recovery"]
check(rec and "last good" in rec[-1]["outcome"], "a damaged main copy is recorded as recovered from the last good copy")

# ---- rule-write failures counted by the last day ----
g = mk()
g.sync_fail_ts = [now - 3 * 86400, now - 90000, now - 100, now - 50]
g.sync_failed = 4
g.sync_log = [{"t": now - 10, "rules": 5, "changed": 0, "write_ms": 20, "read_ms": 5, "bytes": 2048, "first": True}]
r = g._sync_report(now)
check(r["failed"] == 4 and r["failed_24h"] == 2, "two of four failures were in the last 24 hours: %s" % r)

# ---- messages in memory: the cap is counted ----
m = mock(); g = guard(m, floodguard=False); g.EVENTS_MAX = 50
for i in range(120): m.add("Burst Maker %d" % i, "hello there %d" % i, ["6E"], ago=30)
g.poll_once(); g.poll_once()
rc = g.health()["records"]
check(len(g.events) <= 50, "recent messages are capped: %d" % len(g.events))
check(rc["cap_dropped"] >= 70 and rc["cap_hits"] == 1 and rc["cap_peak"] >= 100, "Health says how many were dropped, how many times and the peak: %s" % rc)
check(rc["cap_last_ago_s"] is not None and rc["cap_last_ago_s"] < 60, "and how long ago")
for i in range(60): m.add("Burst Maker %d" % (200 + i), "hello again %d" % i, ["6E"], ago=20)
g.poll_once()
check(g.health()["records"]["cap_hits"] == 1, "the same burst is one episode, not several")

# ---- new-name advice says how much to lean on it ----
g = mk()
g.cfg["channels"] = {"#zzalpha": "00" * 16}
def feed(n_names, hours):
    g.events.clear(); g.sender_history.clear(); g._nn_adv = None
    for i in range(n_names):
        t = now - hours * 3600 + i * (hours * 3600 / max(1, n_names))
        nm = f"ZzNm{i}"
        g.sender_history[nm] = {"first": t, "last": t}
        g.events.append(sg.Event(t, [], nm, "hi", "#zzalpha"))
feed(3, 8); a = g.newname_advice(now).get("#zzalpha")
check(a is None or a["confidence"] == "insufficient", "three names in a few hours is not enough")
feed(12, 15); a = g.newname_advice(now).get("#zzalpha")
check(a and a["confidence"] == "limited", "twelve names over fifteen hours is limited: %s" % a)
feed(30, 21); a = g.newname_advice(now).get("#zzalpha")
check(a and a["confidence"] == "reasonable", "thirty names over twenty-one hours is reasonable: %s" % a)
feed(80, 23.5); a = g.newname_advice(now).get("#zzalpha")
check(a and a["confidence"] == "strong", "eighty names over a day is strong: %s" % a)

# ---- a channel that can't be read: what is kept and what the details say ----
random.seed(7)
g = mk(); tag = 0xd9
def pkt(path): return {"original_path": path, "payload": "%02x" % tag + "00" * 20}
base = int(now // 3600 * 3600) - 30 * 3600
for hr in range(30):
    n = 60 if 10 <= hr <= 12 or 20 <= hr <= 22 else 4        # two busy spells in a quiet channel
    for i in range(n):
        ts = base + hr * 3600 + i * (3600 / n)
        g._deep_rec(tag, ts, pkt(["aa", "bb"] if i % 3 else ["cc"]), 40)
    if hr % 5 == 0:
        g._deep_rec(tag, base + hr * 3600 + 5, pkt([]), 30)
    g._deep_copy({"payload": "%02x" % tag + "00" * 20, "timestamp": base + hr * 3600 + 7})
g.chan_heard[f"h:{tag:02x}"] = {"name": None, "hash": tag, "first": base, "last": now - 120,
                                "days": {time.strftime("%Y-%m-%d", time.localtime(base + 86400 * k)): [100 * (k + 1), 0, []] for k in range(2)}}
d = g.chan_detail({"tag": "d9"})
check(d["found"] and d["messages"] > 300 and d["repeats"] == 30, "messages and repeat receptions are counted apart: %s %s" % (d.get("messages"), d.get("repeats")))
check(d["copies_each"] and d["copies_each"] > 1.0, "receptions for each message are shown")
check(d["busiest_hour"] >= 60 and d["busiest_minute"] >= 1, "busiest hour and minute are shown")
check(len(d["bursts"]) == 2, "two separate busy spells are two bursts: %s" % [(b["start"], b["end"]) for b in d["bursts"]])
check(d["burst_rule"] and "at least" in d["burst_rule"], "the rule for what a burst is is stated")
check(d["hops"]["min"] == 0 and d["hops"]["max"] == 2, "how far it travelled is a spread, not an average: %s" % d["hops"])
check(d["arrivals"][0]["hop"].lower() in ("aa", "cc") and sum(a["share"] for a in d["arrivals"]) in range(99, 102), "first repeaters add to the whole: %s" % d["arrivals"])
check(len(d["series"]) == 48, "forty-eight hours drawn")
q = {x["k"] for x in d["quality"]}
check({"measured", "missing", "estimated"} <= q, "a measurement-quality list says what is measured, estimated and missing")
check(any("airtime" in x["t"].lower() for x in d["quality"]), "and that airtime is not measured here")
check(any("encrypted" in x["t"] for x in d["quality"]), "and that sender and text can't be shown")
check(d["onset"]["first"] == round(base), "first counted is shown")
check(d["interval"] is None or "median_s" in d["interval"], "interval is descriptive")
js = json.dumps(d)
check("sender" not in d and "text" not in d, "no sender or text in the details")
check(g.chan_detail({"tag": "zz"})["found"] is False, "an unknown tag says so")
# only kept for a few channels, saved and restored
for t in range(0x10, 0x10 + 20):
    g._deep_rec(t, now - 60, pkt(["aa"]), 30)
check(len(g.chan_deep) <= g.DEEP_TAGS_MAX, "only a dozen unreadable channels are followed in detail")
g._save_state(force=True); g._save_join()
st = read_state(g.cfg["state_file"])
check("chan_deep" in st and "d9" in st["chan_deep"], "the detail is saved")
g5 = reload(g)
check(g5.chan_deep.get("d9", {}).get("n") == g.chan_deep["d9"]["n"], "and comes back after a restart")
# a damaged record is skipped, not fatal
st2 = dict(st); st2["chan_deep"] = {"d9": {"hours": "x"}, "zz": 5}
g5._apply_state(st2)
check(g5.chan_deep == {}, "damaged detail is ignored")
# nothing here ever reaches a rule
rules = json.dumps(g.build_rules(), default=str)
check("chan_deep" not in rules and "d9" not in rules.lower().replace("0xd9", ""), "the details never feed a rule")

# ---- the same hours as spam on a read channel: only after several bursts, with the base rate ----
g = mk(); g.cfg["channels"] = {"#zzalpha": "00" * 16}
for hr in range(40):
    n = 60 if hr % 6 in (1, 2) else 3
    for i in range(n):
        g._deep_rec(0xd9, base + hr * 3600 + i * 30, pkt(["aa"]), 30)
g.chan_heard["h:d9"] = {"name": None, "hash": 0xd9, "first": base, "last": now, "days": {time.strftime("%Y-%m-%d"): [900, 0, []]}}
for hr in range(40):
    h0 = base + hr * 3600
    g.hist[str(h0)] = {"ch": {"#zzalpha": {"c": 5, "x": 4 if hr % 6 in (1, 2) else 0, "m": 0}}}
d = g.chan_detail({"tag": "d9"})
check(any(r["channel"] == "#zzalpha" and r["matched"] >= 3 for r in d["lineup"]), "repeating overlap with spam on a read channel is shown: %s" % d["lineup"])
for hr in range(40):   # spam in every hour there: overlap means nothing
    g.hist[str(base + hr * 3600)] = {"ch": {"#zzalpha": {"c": 5, "x": 4, "m": 0}}}
check(g.chan_detail({"tag": "d9"})["lineup"] == [], "spam in every hour is not a line-up")
g.chan_deep["d9"]["hours"] = {k: v for k, v in list(g.chan_deep["d9"]["hours"].items())[:5]}
check(g.chan_detail({"tag": "d9"})["lineup"] == [], "fewer than three bursts shows nothing")

# ---- a channel that is read ----
g = mk(); ch = "#zzalpha"; g.cfg["channels"] = {ch: "00" * 16}
for i in range(6):
    n = f"ZzKnown{i}"; g.known[n] = [now - 86400, 5, now - 600 * i] if False else g.known.get(n)
who = g.chan_who.setdefault(ch, {})
who["ZzAnn"] = [now - 3 * 86400, 40, now - 600]
who["ZzBen"] = [now - 3 * 86400, 30, now - 86400 * 2]
who["ZzXq1"] = [now - 2000, 1, now - 2000]; who["ZzXq2"] = [now - 1900, 1, now - 1900]
g.is_known = lambda n: n in ("ZzAnn", "ZzBen")
g.chan_new[ch] = {time.strftime("%Y-%m-%d", time.localtime(now - 86400 * k)): 2 + k for k in range(5)}
g._crowds = lambda: ({(5, "Td")}, set())
g._in_crowd = lambda n, c: n.startswith("ZzXq")
for i in range(7): g.events.append(sg.Event(now - 100 - i, [], "ZzAnn", "hi %d" % i, ch))
d = g.chan_detail({"channel": ch})
check(d["found"] and d["known"]["people"] == 2 and d["known"]["last_24h"] == 1 and d["known"]["last_7d"] == 2, "known people are counted by when they were last heard: %s" % d["known"])
check(d["newcomers"] and d["newcomers"]["median"] and d["newcomers"]["busiest"], "newcomer figures carry their days: %s" % d["newcomers"])
check(d["lookalike"]["size"] == 2 and d["lookalike"]["first"] and d["lookalike"]["last"], "look-alike names: a group size and when first and last seen")
check(not any(w in json.dumps(d).lower() for w in ("disposable", "throwaway", "impersonat")), "with no accusing words")
check(d["velocity"] and d["velocity"][0]["name"] == "ZzAnn" and d["velocity"][0]["vs"] in ("above", "below", "similar"), "a sender's rate now is set against their usual: %s" % d["velocity"])
check(g.chan_detail({"channel": "#nothere"})["found"] is False, "a channel that isn't read says so")


# ---- the People note: held on one channel, heard on another ----
g = mk(); nm = "ZzHeldOne"; g.cfg["channels"] = {"#zzalpha": "00" * 16, "#zzbeta": "11" * 16}
g.blocks["budget:zz1"] = {"kind": "burst", "value": nm, "source": "budget", "channel": "#zzalpha", "created": now, "expires": now + 3600, "id": g._new_id(), "hits": 0}
g.chan_who["#zzalpha"] = {nm: [now - 3600, 40, now - 60]}
g.chan_who["#zzbeta"] = {nm: [now - 3600, 12, now - 120]}
g.known[nm] = [now - 3600, now - 60, 52]
row = {"elsewhere": g._held_elsewhere(nm, {"x": 1})}
check(row["elsewhere"] and row["elsewhere"]["held_on"] == ["#zzalpha"] and row["elsewhere"]["passed_on"][0][0] == "#zzbeta", "a held name shows where it is held and where it passed: %s" % row["elsewhere"])
before = json.dumps({k: v for k, v in g.blocks.items()}, default=str)
g._held_elsewhere(nm, {"x": 1})
check(json.dumps({k: v for k, v in g.blocks.items()}, default=str) == before, "looking at the note changes no hold")
g.blocks["budget:zz1"]["channel"] = "#zzalpha"; g.chan_who["#zzbeta"].pop(nm)
row = {"elsewhere": g._held_elsewhere(nm, {"x": 1})}
check(row["elsewhere"] is None, "no note when it was heard on one channel only")

# ---- the held summary: holding now, kept apart from released and ran-out ----
g = mk()
g.blocks["a"] = {"kind": "burst", "value": "ZzA", "source": "budget", "created": now - 3 * 86400, "expires": now + 7200, "id": g._new_id(), "hits": 0}
g.blocks["b"] = {"kind": "text", "value": "zz", "source": "manual", "created": now - 100, "expires": now + 90000, "id": g._new_id(), "hits": 0}
g.blocks["c"] = {"kind": "text", "value": "old", "source": "budget", "created": now - 9000, "expires": now - 10, "id": g._new_id(), "hits": 0}
for i in range(3):
    e = sg.Event(now - 100 - i, ["aa"], "ZzS%d" % i, "buy now %d" % i, "Public"); e.matched = "a"; e.packet = "pk%d" % i; g.events.append(e)
g.labels["pk0"] = "spam"
hs = g.held_summary(now)["now"]
check(hs["blocks"] == 1 and hs["yours"] == 1, "blocks in place are SpamGuard's own and yours, and an ended one is not counted: %s" % hs)
check(hs["oldest_running_s"] >= 3 * 86400 - 5 and 7000 <= hs["longest_left_s"] <= 7300, "oldest running and longest left: %s" % hs)
check(hs["caught_24h"] == 3 and hs["unreviewed_24h"] == 2, "caught in a day and how many are still unreviewed: %s" % hs)

# ---- the experimental setting for new channels ----
def setauto(g, v):
    g.file_cfg["auto_protect_channels"] = v; g.cfg["auto_protect_channels"] = v
def tick(g, hours=0.0, wall=None):
    """One pass of the minute check with the clock that does not jump moved on by 'hours' (in 5-minute steps, as a loop would)."""
    real = time.monotonic; cur = [real()]
    time.monotonic = lambda: cur[0]
    try:
        g._auto_mono = cur[0]
        steps = int(hours * 12)
        for _ in range(steps):
            cur[0] += 300; g._auto_chan_tick(wall if wall else time.time())
        if not steps: g._auto_chan_tick(wall if wall else time.time())
    finally:
        time.monotonic = real
def found(g, name, msgs=40, names=8):
    g.chan_heard[f"n:{name}"] = {"name": name, "hash": sg.channel_hash_byte(sg.hashtag_secret(name)), "first": now - 3600, "last": now,
                                 "days": {time.strftime("%Y-%m-%d"): [msgs, names, []]}}
    g.chan_who[name] = {f"ZzPerson{i}": [now - 3000, 3, now - 100] for i in range(names)}
check(sg.DEFAULT_CONFIG["auto_protect_channels"] is False, "it is off by default")
meta = [m for m in sg.SETTINGS_META if m["key"] == "auto_protect_channels"]
check(meta and meta[0]["group"] == "Experimental" and "experimental" in meta[0]["label"].lower(), "and listed as experimental")
g = mk(); found(g, "#zzold")
g.auto_chan_base = None
tick(g)                                                   # off: nothing happens
check(g.auto_chan == {} and g.auto_chan_base is None, "while off it does nothing at all")
setauto(g, True)
tick(g)
check(g.auto_chan_base is not None and "#zzold" in g.auto_chan_base and g.auto_chan == {}, "switching it on leaves every channel that already exists alone")
found(g, "#zznew"); found(g, "#zz-bots"); found(g, "#zzweather")
g.openhop_channels = {"private room": "22" * 16, "#zzlisted": sg.hashtag_secret("#zzlisted")}
tick(g)
check("#zznew" in g.auto_chan and g.auto_chan["#zznew"]["state"] == "watch", "a new hashtag channel starts in a watch")
check("#zznew" in g.cfg["channels"] and "#zznew" in g.watch_channels, "it is read and counted only")
check("#zzlisted" in g.auto_chan, "one openHop lists is handled the same way")
check("#zz-bots" not in g.auto_chan and "#zzweather" not in g.auto_chan, "channels that look like bots or weather are left alone")
check("private room" not in g.auto_chan and "private room" not in g.cfg["channels"], "private channels are left alone")
check(any("#zznew" in n for n in [x.get("text", x) if isinstance(x, dict) else str(x) for x in g.notes]) if hasattr(g, "notes") else True, "it is noted in Activity")
tick(g, 71)
check(g.auto_chan["#zznew"]["state"] == "watch" and "#zznew" in g.watch_channels, "after 71 hours it is still only counting")
check(70 < g.auto_chan["#zznew"]["watched_s"] / 3600 <= 71.1, "the watch counted %.1f hours" % (g.auto_chan["#zznew"]["watched_s"] / 3600))
tick(g, 0, wall=now + 30 * 86400)                         # the wall clock jumps a month: nothing is completed early
check(g.auto_chan["#zznew"]["state"] == "watch", "a clock jump does not finish the watch")
# a stalled loop does not count: ten hours of nothing is five minutes
real = time.monotonic; cur = [real()]; time.monotonic = lambda: cur[0]
try:
    g._auto_mono = cur[0]; before = g.auto_chan["#zznew"]["watched_s"]; cur[0] += 36000; g._auto_chan_tick(now)
finally: time.monotonic = real
check(g.auto_chan["#zznew"]["watched_s"] - before <= 300.001, "a stalled loop adds at most five minutes")
# restart in the middle of the watch
g._save_state(force=True); g._save_join()
g2 = reload(g)
check(g2.auto_chan["#zznew"]["state"] == "watch" and abs(g2.auto_chan["#zznew"]["watched_s"] - g.auto_chan["#zznew"]["watched_s"]) < 1, "a restart keeps the watch where it was")
check("#zznew" in g2.watch_channels and g2.auto_chan_base is not None, "and the channel is still only counting")
setauto(g2, True)
tick(g2)
check(abs(g2.auto_chan["#zznew"]["watched_s"] - g.auto_chan["#zznew"]["watched_s"]) < 1, "the first check after a restart adds nothing")
# enough time but not enough heard: it keeps counting
g3 = mk(); setauto(g3, True); tick(g3); found(g3, "#zzquiet", msgs=4, names=2); tick(g3)
tick(g3, 73)
check(g3.auto_chan["#zzquiet"]["state"] == "watch" and g3.auto_chan["#zzquiet"]["waiting"], "72 hours is a minimum: too little heard, so it keeps counting: %s" % g3.auto_chan["#zzquiet"]["waiting"])
check("#zzquiet" in g3.watch_channels, "and nothing is blocked there")
found(g3, "#zzquiet", msgs=60, names=9)
tick(g3, 0.5)
check(g3.auto_chan["#zzquiet"]["state"] == "on" and "#zzquiet" not in g3.watch_channels, "once enough is heard protection switches on")
row = g3._auto_row("#zzquiet", time.time())
check(row["state"] == "on" and row["on_at"], "the row says when it switched on")
# what would have been held during the watch is kept apart
g4 = mk(); setauto(g4, True); tick(g4); found(g4, "#zzcount", 50, 8); tick(g4)
e = sg.Event(time.time() + 1, ["aa"], "ZzX", "buy buy", "#zzcount"); e.matched = "text:zz"; g4.events.append(e)
tick(g4, 1)
check(g4.auto_chan["#zzcount"]["would"] == 1, "messages that would have been held during the watch are counted")
tick(g4, 72)
a = g4.auto_chan["#zzcount"]
check(a["state"] == "on" and a["would"] == 1, "and carried over when it switches on")
# undo, and a choice of yours always wins
r = g4.action("auto_chan_undo", {"name": "#zzcount"})
check("#zzcount" in g4.watch_channels and g4.auto_chan["#zzcount"]["state"] == "off" and "#zzcount" in g4.auto_chan_off, "undo puts it back to counting only and it is never handled again")
tick(g4, 100)
check("#zzcount" in g4.watch_channels, "and it stays that way")
g5 = mk(); setauto(g5, True); tick(g5); found(g5, "#zzmine", 50, 8); tick(g5)
g5.action("channel_blocking", {"name": "#zzmine", "mode": "full"})   # you choose Block spam by hand
tick(g5, 1)
check(g5.auto_chan["#zzmine"]["state"] == "off" and "#zzmine" not in g5.watch_channels, "a setting you chose by hand is never overwritten")
g6 = mk(); setauto(g6, True); tick(g6); found(g6, "#zzgone", 50, 8); tick(g6)
g6.action("remove_channel", {"name": "#zzgone"}); tick(g6, 1)
check(g6.auto_chan["#zzgone"]["state"] == "off" and "#zzgone" not in g6.cfg["channels"], "a channel you removed is not brought back")
# fail safe: a card that can't be written
g7 = mk(); setauto(g7, True); tick(g7); found(g7, "#zzfail", 50, 8); tick(g7)
g7._save_failures = 3
tick(g7, 73)
check(g7.auto_chan["#zzfail"]["state"] == "watch" and "#zzfail" in g7.watch_channels, "if the state can't be saved it stays counting only")
g7._save_failures = 0; tick(g7, 0.5)
check(g7.auto_chan["#zzfail"]["state"] == "on", "and goes on once it can")
# a channel that starts to look like a bot channel never switches on
g8 = mk(); setauto(g8, True); tick(g8); found(g8, "#zzhello", 50, 8); tick(g8)
g8.bot_channel = lambda n: "a bot" if n == "#zzhello" else None
tick(g8, 73)
check("#zzhello" in g8.watch_channels and g8.auto_chan["#zzhello"]["state"] == "watch", "a channel that now looks like a bot stays counting only")
# switching the setting off
g4b = mk(); setauto(g4b, True); tick(g4b); found(g4b, "#zzoff", 50, 8); tick(g4b); tick(g4b, 10)
w0 = g4b.auto_chan["#zzoff"]["watched_s"]; setauto(g4b, False); tick(g4b, 100)
check(g4b.auto_chan["#zzoff"]["watched_s"] == w0 and "#zzoff" in g4b.watch_channels, "switched off, nothing moves and nothing is blocked")
check(g4b._auto_row("#zzoff", now) is None, "and the page shows no countdown")
# damaged saved records are ignored and leave a channel counting only
st = {"auto_chan": {"#zzbad": {"state": "on"}, "#zzok": {"state": "watch", "found": now, "watched_s": 5}}, "auto_chan_base": ["#zzold"], "auto_chan_off": ["#zzx"]}
g9 = mk(); g9._apply_state(dict(read_state(g9.cfg["state_file"]) if os.path.exists(g9.cfg["state_file"] + ".gz") else {}, **st))
check("#zzbad" not in g9.auto_chan and "#zzok" in g9.auto_chan, "a damaged record is dropped, a good one kept")
# nothing here reaches a rule by itself, and turning it off changes no rule
ga = mk(); gb = mk(); setauto(ga, True)
check(json.dumps(ga.build_rules(), default=str) == json.dumps(gb.build_rules(), default=str), "the setting alone adds no rule")

print(f"testbuild676: {ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
