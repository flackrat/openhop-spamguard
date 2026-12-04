# 6.64.0: the settling rule counts both repeater sources, the undo secret that cannot be saved is said on Health,
# map candidates are complete records, quiet holds from Spam answers end sooner (Experimental), and the review pack
# and replay tool are honest about what they know. Made-up names only.
import os, sys, time, logging, subprocess, tempfile
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
HERE = os.path.dirname(os.path.abspath(__file__))

# --- settling: a repeater first heard minutes ago counts for the map but not for blocking, from either source
g = guard(mock()); now = time.time()
old_k, new_k = "AB" + "1" * 62, "AB" + "2" * 62
g.node_ids[old_k] = now - 3600; g.node_first[old_k] = now - 3 * 86400
g.node_ids[new_k] = now - 60; g.node_first[new_k] = now - 60
g.repeaters = {"ts": now, "list": [{"key": old_k, "name": "Old Hill", "seen": now, "lat": 39.0, "lon": -96.8},
                                    {"key": new_k, "name": "New Hill", "seen": now, "lat": 39.2, "lon": -96.9}]}
g._rep_idx = None
check(g.code_share("AB")["others"] == 2, "the map counts both repeaters")
check(g.code_share("AB", settled=True)["others"] == 1, "blocking leaves out the one first heard minutes ago, even when openHop's list has it")
check(g.code_confidence("AB", settled=True) == "confirmed", "so a burst of new adverts cannot make a code look shared")

# --- candidates for the map are full records with places, and the total is honest when they are capped
cc = g.code_check("AB", ["ZZ"])
check(cc["cands_total"] == 2 and len(cc["cands"]) == 2 and all(c["lat"] is not None for c in cc["cands"]), f"candidate records carry places: {cc}")
for i in range(10):
    k = "CD%02d" % i + "0" * 60
    g.repeaters["list"].append({"key": k, "name": f"R{i}", "seen": now, "lat": 39.0 + i / 10, "lon": -96.8})
cc = g.code_check("CD", ["ZZ"])
check(cc["cands_total"] == 10 and len(cc["cands"]) == 8 and len(cc["names"]) == 6, "ten share a code: eight records, six names, the true total")

# --- an undo secret that cannot be saved is said on Health
d = tempfile.mkdtemp(prefix="sg-salt-")
blocker = os.path.join(d, "file"); open(blocker, "w").write("x")
g2 = guard(mock()); g2.cfg["state_file"] = os.path.join(blocker, "sub", "state.json"); g2._undo_salt = None
if hasattr(g2, "_undo_salt"): del g2.__dict__["_undo_salt"]
_ = g2.undo_salt
check(any("could not save the secret" in w for w in g2.health()["warnings"]), "Health says the secret could not be saved")
g3 = guard(mock())
_ = g3.undo_salt
check(not any("could not save the secret" in w for w in g3.health()["warnings"]), "and says nothing when it was saved")

# --- Experimental: a quiet hold from a Spam answer ends after a day
check(sg.DEFAULT_CONFIG["idle_answer_holds"] is False, "off by default")
g4 = guard(mock()); t = time.time()
g4._add_block("a-quiet", "text", "made up spam line one", "made up", "manual", ttl=7 * 86400); g4.blocks["a-quiet"]["answer"] = "k1"; g4.blocks["a-quiet"]["created"] = t - 2 * 86400
g4._add_block("a-busy", "text", "made up spam line two", "made up", "manual", ttl=7 * 86400); g4.blocks["a-busy"]["answer"] = "k2"; g4.blocks["a-busy"]["created"] = t - 2 * 86400; g4.blocks["a-busy"]["last_hit"] = t - 3600
g4._add_block("a-own", "text", "made up spam line three", "made up", "manual", ttl=7 * 86400); g4.blocks["a-own"]["created"] = t - 2 * 86400
g4._expire_blocks(t)
check({"a-quiet", "a-busy", "a-own"} <= set(g4.blocks), "with the setting off nothing ends early")
g4.apply_settings({"idle_answer_holds": True}); g4._expire_blocks(t)
check("a-quiet" not in g4.blocks and "a-busy" in g4.blocks and "a-own" in g4.blocks, "on: only the quiet hold made from an answer ends; a busy one and one you typed stay")

# --- Experimental: repeats that change a little each time
import types
check(sg.DEFAULT_CONFIG["repeat_discount"] is False, "repeat discount is off by default")
check(sg.NUMBER_TAIL.sub("", "free gravel at the gate 12") == "free gravel at the gate" and sg.NUMBER_TAIL.sub("", "free gravel at the gate 12 3") == "free gravel at the gate",
      "numbers at the end are left out")
check(sg.NUMBER_TAIL.sub("", "test 3 from the car today") == "test 3 from the car today", "a number inside a message stays")
g5 = guard(mock()); g5.sender_history["Quarry Walker"] = {"count": 5, "first": time.time() - 3600, "last": time.time()}
ev_ = types.SimpleNamespace(sender="Quarry Walker", random=False, obfuscated=False)
check(not g5.suspect(ev_), "a name that said five things looks established")
check(g5.suspect(ev_, same=4), "but five exact repeats of one message count as one: still looks new")
check(not g5.suspect(ev_, same=2), "two repeats are not enough to hide a name with history")

def campaign(on):
    m = mock(); g = guard(m, floodguard=False); g.apply_settings({"mode": "protect", "repeat_discount": on})
    for i in range(8): m.add(f"Regular {i}", "Lovely morning on the hill, clear skies and good signal", ["4C", "2F"], ago=90000 - i * 9000)
    t = 0
    for n in range(8):
        for c in range(3):
            m.add(f"Quarry{n}x{n}7", "Free gravel delivery at the quarry gate today only call now", ["C4", "9D"], ago=600 - t * 5); t += 1
    g.poll_once(); g.last_sync = 0; g.sync_pending = True; g.poll_once()
    return g
off_, on_ = campaign(False), campaign(True)
check(len(on_.blocks) > len(off_.blocks), f"a slogan repeated three times by each of eight made-up names is held sooner with it on ({len(off_.blocks)} blocks off, {len(on_.blocks)} on)")
check(not any("lovely morning" in str(b.get("value", "")).lower() for b in on_.blocks.values()), "and the regulars' chat is not held")

# --- a candidate first heard after the spam is marked as such, and stays a candidate
g6 = guard(mock()); t6 = time.time()
g6.code_check = lambda code, sec: {"verdict": "next", "next_to": [{"name": "Old Hill"}, {"name": "New Hill"}], "names": ["Old Hill", "New Hill"],
    "cands": [{"name": "Old Hill", "lat": 39.0, "lon": -96.8, "next": True, "first_heard": t6 - 3 * 86400},
              {"name": "New Hill", "lat": 39.2, "lon": -96.9, "next": True, "first_heard": t6 - 60}], "cands_total": 2}
at = g6.attribution({"code": "AB", "kind": "id", "exact": 5, "d7": 5, "shared": {"others": 1}, "last": t6 - 7200}, ["ZZ"])
late = {c["name"]: c["late"] for c in at["cands"]}
check(at["state"] == "ambiguous" and late == {"Old Hill": False, "New Hill": True} and len(at["cands"]) == 2,
      f"both stay candidates; only the one first heard after the spam is marked late: {at}")

# --- Experimental: a newcomer behind a blocked repeater can still become known once other ways in have been seen
def newcomer(on, other_ways, blocked_way=0):
    g = guard(mock()); g.apply_settings({"newcomer_relief": on}); now_ = time.time()
    g._add_block("hop:C4", "hop", "C4", "made up", "manual", ttl=86400)
    homes = {}
    if other_ways: homes["4C"] = other_ways
    if blocked_way: homes["C4"] = blocked_way
    if homes: g.homes["Quarry Walker"] = homes
    if homes: g.sender_history["Quarry Walker"] = {"first": now_ - 3600, "count": sum(homes.values()), "hops": set(homes)}
    e = sg.Event(now_, ["C4", "9D"], "Quarry Walker", "Is the track open at the quarry today", "Public"); e.first_hop = "C4"; e.random = False; e.matched = False
    g.learn_sender(e, False)
    return (g.known.get("Quarry Walker") or [0, 0, 0])[2]
check(sg.DEFAULT_CONFIG["newcomer_relief"] is False, "newcomer relief is off by default")
check(newcomer(False, 2) == 0, "off: a message that starts at a blocked repeater never counts")
check(newcomer(True, 2) == 1, "on: it counts once two of its messages have arrived another way in")
check(newcomer(True, 1) == 0, "on: one message by another way is not enough")
check(newcomer(True, 1, blocked_way=2) == 0, "on: two by the blocked repeater plus one other is not enough")
check(newcomer(True, 3, blocked_way=1) == 1, "on: three by another way count even with one by the blocked repeater")
check(newcomer(True, 0) == 0, "on: a name never heard another way is not helped")
check(newcomer(True, False) == 0, "on, but with no other way in seen: it still does not count")

# --- the review pack no longer says tests passed when it does not know
od = tempfile.mkdtemp(prefix="sg-pack-")
r = subprocess.run([sys.executable, os.path.join(HERE, "..", "tools", "review_pack.py"), "--out", od, "--part-chars", "30000", "--base", "HEAD~1"], capture_output=True, text=True)
txt = "".join(open(os.path.join(od, f)).read() for f in sorted(os.listdir(od)) if f.endswith(".md"))
check("\n## Test files changed (not included; the test run above passed)" not in txt, "no unconditional 'the test run above passed' heading")

# --- replay: answers that differ between files are counted, and the delay is called an estimate
sys.path.insert(0, os.path.join(HERE, ".."))
import replay
def wlog(path, label):
    import json
    rows = [{"type": "msg", "ts": 1000.0, "sender": "Quarry Walker", "text": "a made-up line", "path": ["C4"], "channel": "Public", "packet": "pk1", "caught_by": None},
            {"type": "label", "ts": 1001.0, "packet": "pk1", "label": label}]
    open(path, "w").write("".join(json.dumps(x) + "\n" for x in rows))
a, b = os.path.join(d, "a.jsonl"), os.path.join(d, "b.jsonl")
wlog(a, "spam"); wlog(b, "not_spam")
try:
    replay.load_all([a, b])
    check(len(replay.load_all.collisions) == 1, f"one answer that differs between two files is counted: {replay.load_all.collisions}")
except Exception as e:
    check(False, f"load_all on two small logs: {e}")
src = open(os.path.join(HERE, "..", "replay.py")).read()
check("estimated delay to first hold" in src and "not the engine's own campaign grouping" in src, "the delay is labelled an estimate")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
