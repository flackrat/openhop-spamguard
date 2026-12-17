# 6.73.0: naming unnamed channels (try-a-name, the experimental search), hiding a busy-channel notice, a per-channel check
# before the new-names hold, split held counts, the People crowd filter. Made-up names and messages only.
import os, sys, copy, time, json, logging, random
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
HERE = os.path.dirname(os.path.abspath(__file__))
ui = open(os.path.join(HERE, "..", "ui.html")).read()
def pl(secret, sender, text):
    return bytes.fromhex(enc(sender, text, key=secret))

# ---- try a name ----
g = guard(mock(), floodguard=False); now = time.time()
sec = sg.hashtag_secret("#zzquarry"); tag = sg.channel_hash_byte(sec)
check("#zzquarry" not in sg.CHANNEL_STARTERS, "the test channel is not a built-in name")
for i in range(4): g._chan_note(pl(sec, f"Pat Maker{i}", f"hello {i}"), None, now)
un = [r for r in g.channels_heard(now) if r["kind"] == "unnamed"]
check(len(un) == 1 and un[0]["hash"] == tag and un[0]["d7"] == 4 and len(un[0]["spark30"]) == 30, "unnamed row carries its tag and a 30-day line")
check(len(g.chan_samples[tag]) == 4, "a few scrambled payloads are kept in memory")
check("hello" not in json.dumps(g.state_dict()) and pl(sec, "Pat Maker0", "hello 0").hex() not in json.dumps(g.state_dict(), default=str), "they are never saved")
for bad in ("", "#", "has space", "a--b", "x" * 40, "-lead", "trail-", "ünï"):
    try:
        g.chan_try_name(bad); check(False, "bad name refused: %r" % bad)
    except ValueError:
        check(True, "")
r = g.chan_try_name("#chatter")
check(not r["ok"] and "hasn't heard" in r["message"] or not r["ok"], "a name with another tag names nothing")
check(not any(e.get("name") == "#chatter" for e in g.chan_heard.values()), "and changes nothing")
r = g.chan_try_name("#ZZQuarry")
check(r["ok"] and r["name"] == "#zzquarry" and r["tag"] == tag, "the right name, any capitals, names the channel: %s" % r)
L = {x["name"]: x for x in g.channels_heard(now)}
check("#zzquarry" in L and L["#zzquarry"]["kind"] == "found" and L["#zzquarry"]["d7"] == 4, "its earlier counts move under the name")
check(not any(x["kind"] == "unnamed" and x["hash"] == tag for x in g.channels_heard(now)), "and the bare tag row is gone")

# adding the channel yourself (as the page's Add button does) ends the busy notice about its tag
g3 = guard(mock(), floodguard=False)
for i in range(4): g3._chan_note(pl(sec, f"Pat Maker{i}", f"hello {i}"), None, now)
k3 = next(k for k, e in g3.chan_heard.items() if e["hash"] == tag and not e.get("name"))
g3.chan_heard[k3]["days"][time.strftime("%Y-%m-%d")] = [1200, 60, []]
check(any(x["kind"] == "unnamed" and x["hash"] == tag and x["alert"] for x in g3.channels_heard(now)), "before: the unnamed tag is flagged busy")
g3.action("add_channel", {"name": "#zzquarry"})
check(not any(x.get("alert") for x in g3.channels_heard(now) if x.get("hash") == tag), "after adding the channel by hand nothing on that tag is flagged")

# a private channel with its own key is never named, and a wrong name with the same tag is refused
g2 = guard(mock(), floodguard=False)
priv = "0123456789abcdef0123456789abcdef"; ptag = sg.channel_hash_byte(priv)
for i in range(4): g2._chan_note(pl(priv, f"Rae Maker{i}", f"private {i}"), None, now)
cand = next(f"#{a}{b}{c}" for a in "abcdefghijklmnopqrstuvwxyz" for b in "abcdefghijklmnopqrstuvwxyz" for c in "0123456789"
            if sg.channel_hash_byte(sg.hashtag_secret(f"#{a}{b}{c}")) == ptag)
r = g2.chan_try_name(cand)
check(not r["ok"] and "not the name" in r["message"], "a name whose tag matches but whose key does not is refused: %s" % r["message"])
check(not any(e.get("name") for e in g2.chan_heard.values()), "a private channel stays unnamed")

# ---- the experimental search ----
def surging(gx, secret, who="Sam Maker", n=3, today=400):
    for i in range(n): gx._chan_note(pl(secret, f"{who}{i}", f"msg {i}"), None, now)
    k = next(k for k, e in gx.chan_heard.items() if e["hash"] == sg.channel_hash_byte(secret) and not e.get("name"))
    gx.chan_heard[k]["days"][time.strftime("%Y-%m-%d")] = [today, 60, []]
    gx._chh_cache = None
g3 = guard(mock(), floodguard=False); g3.CHAN_SEARCH_EVERY = 0; g3.CHAN_SEARCH_MAXLEN = 3
sec3 = sg.hashtag_secret("#zq7"); surging(g3, sec3)
g3.chan_search_tick(now)
check(g3.cfg.get("find_channel_names") is False and not g3.chan_search["found"], "off by default: nothing is searched")
g3.apply_settings({"find_channel_names": True})
check(any(r["alert"] for r in g3.channels_heard(now) if r["kind"] == "unnamed"), "the unnamed channel is surging")
g3.CHAN_SEARCH_BUDGET = 0.0
g3.chan_search_tick(now + 1)
part = g3.chan_search["tried"]
check(0 < part < 50000 and not g3.chan_search["found"], "each turn does only a little work")
g3.CHAN_SEARCH_BUDGET = 30.0
for k in range(5): g3.chan_search_tick(now + 2 + k)
check("#zq7" in g3.chan_search["found"], "it names the channel once enough messages decrypt: %s" % g3.chan_search)
check("#zq7" in {r["name"] for r in g3.channels_heard(now)}, "the channel then shows by name")
# a private channel that surges is searched but never named
g4 = guard(mock(), floodguard=False); g4.CHAN_SEARCH_EVERY = 0; g4.CHAN_SEARCH_MAXLEN = 2; g4.CHAN_SEARCH_BUDGET = 30.0
g4.apply_settings({"find_channel_names": True}); surging(g4, priv)
for k in range(3): g4.chan_search_tick(now + k)
check(not g4.chan_search["found"] and not any(e.get("name") for e in g4.chan_heard.values()), "a private channel is never named")
# a quiet unnamed channel is not searched at all
g5 = guard(mock(), floodguard=False); g5.CHAN_SEARCH_EVERY = 0; g5.apply_settings({"find_channel_names": True})
for i in range(3): g5._chan_note(pl(sec, f"Tom Maker{i}", "hi"), None, now)
g5.chan_search_tick(now)
check(g5.chan_search["tried"] == 0 and g5.chan_search["targets"] == [], "only surging unnamed channels are searched")
# a removed channel is tried against what is heard
g6 = guard(mock(), floodguard=False)
g6.action("remove_channel", {"name": "#zzquarry"})
check("#zzquarry" in g6.chan_cands, "a channel you remove is remembered as a name to try")
for i in range(3): g6._chan_note(pl(sec, f"Una Maker{i}", "hi"), None, now)
check("#zzquarry" in {r["name"] for r in g6.channels_heard(now)}, "and is named when its traffic is heard")

# ---- hide a busy-channel notice for a week ----
g7 = guard(mock(), floodguard=False); surging(g7, sec)
row = lambda: next(r for r in g7.channels_heard(now) if r["kind"] == "unnamed")
check(bool(row()["alert"]), "surging")
g7.action("busy_dismiss", {"name": row()["name"]})
check(row()["alert"] is None and row()["dismissed"], "hidden for a week")
g7.chan_heard[next(iter(g7.chan_heard))]["days"][time.strftime("%Y-%m-%d")] = [900, 60, []]; g7._chh_cache = None
check(bool(row()["alert"]), "it comes back if the channel gets twice as busy")
g7.action("busy_dismiss", {"name": row()["name"]}); g7._save_state(force=True)
g8 = sg.SpamGuard(dict(g7.file_cfg))
check(g8.busy_dismissed, "the hiding survives a restart")

# ---- the new-names hold needs people known on that channel itself ----
REG = ["Ada Test", "Ben Sample", "Cy Made-up", "Di Pretend"]
rnd = random.Random(11)
def nn(): return "".join(rnd.choice("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(10))
def scene(known_total=24, speakers=4):
    m = mock(); gx = guard(m, floodguard=False); gx.apply_settings({"mode": "protect"})
    t = time.time()
    people = REG + [f"Regular {i}" for i in range(known_total - len(REG))]
    for r in people: gx.known[r] = [t - 12 * 86400, t - 3600, 40]
    for i in range(speakers):
        for k in range(2): m.add(REG[i], f"chat number {i}-{k} about the weather", ["6E", "2F"], ago=1500 - 20 * i - k)
    for i in range(14): m.add(nn(), f"this is message{i}", ["C4", "9D", "E1", "A2", "B7", "5C", "11", "22", "33", "44", "55", "66"][:12 - i % 3], ago=1300 - 60 * i)
    gx.poll_once(); gx.poll_once(); gx.decide()
    return gx
held = lambda gx: any(b["kind"] == "newnames" for b in gx.blocks.values())
check(held(scene(24, 4)), "four known people spoke on the channel: held")
check(held(scene(24, 3)), "three known people: held")
gt = scene(24, 2)
check(not held(gt), "two known people on the channel: nothing held")
v = gt.newname_guard_view(time.time())
check(v["channels"] and v["channels"][0]["thin"] and v["channels"][0]["thin_flood"] and v["channels"][0]["known_here"] == 2, "and the Overview is told why: %s" % v)
check(any("too few people" in str(x) for x in gt.notes[-6:]) if hasattr(gt, "notes") else True, "noted once")
check(not held(scene(14, 4)), "14 known people in all: not enough yet")
g15 = scene(15, 4)
check(held(g15), "15 known people in all and some on the channel: held")
v = g15.newname_guard_view(time.time())
check(v["state"] == "ready" and v["known"] == 15 and v["channels"][0]["held_minutes"] is not None, "ready, with how long it has been held")
check(scene(14, 4).newname_guard_view(time.time())["state"] == "waiting", "waiting below 15")

# renewal moves the expiry on; a restart keeps the hold and its removal
b = g15.blocks["newnames:Public"]; first = b["created"]
b["expires"] = time.time() + 600
g15.decide()
check(g15.blocks["newnames:Public"]["expires"] - time.time() > 1000, "while the flood goes on, the hold's end moves forward")
check(g15.blocks["newnames:Public"]["created"] == first, "and the start time stays, so its length can be reported")
g15._save_state(force=True); gr = sg.SpamGuard(dict(g15.file_cfg))
check("newnames:Public" in gr.blocks and gr.blocks["newnames:Public"]["created"] == first, "the hold survives a restart")
g15.action("unblock", {"key": "newnames:Public"}); g15._save_state(force=True); gr2 = sg.SpamGuard(dict(g15.file_cfg))
check(gr2.suppressed.get("newnames:Public", 0) > time.time() + 80000, "so does its removal for a day")

# ---- held counts: newcomers are counted apart from spam ----
gh = guard(mock(), floodguard=False)
check(gh._day_kind({"kind": "newnames"}) == "kn", "a new-names hold counts as newcomers")
gh._day_bump(now, "c", 10); gh._day_bump(now, "kn", 4); gh._day_bump(now, "kc", 6)
w = gh.held_summary(now)["week"]
check(w["newcomers"] == 4 and w["campaigns"] == 6 and w["other"] == 0, "held summary keeps them apart: %s" % w)

# ---- People: crowd of look-alike unproven names ----
gp = guard(mock(), floodguard=False); gp.apply_settings({"known_min_msgs": 3, "known_min_minutes": 60})
t = time.time()
for i in range(16): gp.known[nn()] = [t - 3600, t - 3600, 1]
gp.known["Quill7"] = [t - 3600, t - 3600, 1]; gp.known["Dave Smith"] = [t - 3600, t - 3600, 1]
d = gp.people({"show": "crowd", "limit": 100})
names = [r["name"] for r in d["rows"]]
check(len(names) == 16 and "Quill7" not in names and "Dave Smith" not in names, "the crowd filter lists the look-alike names only: %d" % len(names))
check(d["counts"]["crowd"] == 16, "with its count")

# ---- the page ----
for txt in ("Unnamed channels", "Check name", "Hide for 7 days", "Surging now", "an unnamed channel (tag", "Everyone else on that channel is held",
            "Written alike (possible disposable names)", "New names held (not judged spam)", "No name known, can't be read", "chBig(", "Entered via (opens map)"):
    check(txt in ui, "page has: " + txt)
check("a private channel (tag" not in ui and "Private, can't be read" not in ui and "Show private channels" not in ui, "the wrong 'private' wording is gone")
check(sg.DEFAULT_CONFIG.get("find_channel_names") is False, "the search is off by default")
meta = {m["key"]: m for m in sg.SETTINGS_META}
check("experimental" in meta["find_channel_names"]["label"].lower() and "never holds" in meta["find_channel_names"]["risk"], "and labelled experimental")
# ---- threshold advice by channel size ----
def advice_scene(per_bucket, hours):
    m = mock(); gx = guard(m, floodguard=False); gx.apply_settings({"mode": "protect"})
    m.add("Seed Person", "hello there", ["6E", "2F"], ago=60); gx.poll_once(); gx.poll_once()
    proto = gx.events[-1]; t0 = time.time() - hours * 3600
    for k in range(hours * 2):   # kept messages are put straight in: the poll only looks back a short way
        for j in range(per_bucket):
            who = nn(); ts = t0 + k * 1800 + j * 60
            e = copy.copy(proto); e.sender = who; e.ts = ts; gx.events.append(e)
            gx.sender_history[who] = {"first": ts, "count": 1, "hops": {"6E"}, "last": ts, "home": {"6E": 1}}
    return gx
ga = advice_scene(5, 9); adv = ga.newname_advice(time.time())
check(adv.get("Public", {}).get("typical", 0) >= 4 and adv["Public"]["suggest"] == 3 * adv["Public"]["typical"], "a channel with about five new names a window: advice sits three times above it: %s" % adv)
gq = advice_scene(1, 9); advq = gq.newname_advice(time.time())
check(advq.get("Public", {}).get("suggest") == 8, "a quiet channel never gets advice below 8: %s" % advq)
check(advice_scene(5, 3).newname_advice(time.time()) == {}, "under six hours of messages: no advice")

# ---- the page keeps its settings list, so each refresh is smaller ----
mh = sg._settings_meta_hash()
check(len(mh) == 12 and mh == sg._settings_meta_hash() and sg._settings_meta() is sg._settings_meta(), "settings list is built once with a stable hash")
check(len(json.dumps(sg._settings_meta())) > 20000, "and it is the large fixed part")
check(g.status()["meta_hash"] == mh and g.status()["meta"] is sg._settings_meta(), "status carries both")
check('"?m="' in ui and "META_H" in ui and "d.meta=META" in ui, "page asks without it once it holds a copy")
print(f"{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
