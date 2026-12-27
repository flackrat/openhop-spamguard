# Red team, varied attacks (6.80.0): each known way of dodging the new-names hold and the junk holds, then the same
# attack changed in the cheap ways a spammer can change it (name length, symbols, pace, route). Made-up values only.
import time, logging, random
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
rnd = random.Random(21)
KB = "ABCDEFGHJKLMNPQRSTUVWXYZ0123456789"
SYM = "?[]{}^`*$%<:;>=£"
def kbname(n=9, syms=SYM):
    s = [rnd.choice(KB) for _ in range(n)]
    for i in rnd.sample(range(n), 2): s[i] = rnd.choice(syms)
    return "".join(s)
PEOPLE = ["Ola Tester", "Pip Sample", "Quinn Madeup", "Rae Pretend", "Sol Example", "Tam Invented", "Uma Placeholder",
          "Val Fictional", "Wyn Imagined", "Xan Notreal", "Yas Dummy", "Zed Mockup", "Abi Trial", "Bo Dryrun"]
def ordinary(i): return PEOPLE[i % len(PEOPLE)] + (" %d" % (i // len(PEOPLE) + 2) if i >= len(PEOPLE) else "")
def base(hop="C4"):
    m = mock(); g = guard(m, floodguard=False); g.apply_settings({"mode": "protect"})
    t = time.time()
    for r in [f"Regular {i}" for i in range(24)]: g.known[r] = [t - 12 * 86400, t - 3600, 40]
    for i in range(6):
        for k in range(2): m.add(f"Regular {i}", f"weather chat {i}-{k} lovely day", ["6E", "2F"], ago=1700 - 20 * i - k)
    return g, m
def run(names, gap, hop=lambda i: "C4", ago0=None):
    g, m = base()
    n = len(names); ago0 = ago0 if ago0 is not None else gap * (n - 1) + 60
    for i, nm in enumerate(names): m.add(nm, f"different made-up line {i} {rnd.randint(0, 999)}", [hop(i), "9D"], ago=ago0 - gap * i)
    g.poll_once(); g.poll_once(); g.decide()
    return g, m
ev = lambda name, hop="C4", text="hello there": sg.Event(time.time(), [hop, "AA"], name, text, "Public")
KEY = "newnames:Public"

# 1. Pace: a fast flood, then the same flood spread over two hours
for n, gap, expect in [(14, 40, True), (11, 150, False), (22, 330, True), (14, 500, False)]:
    g, _ = run([ordinary(i) + " " + str(i) for i in range(n)], gap)
    check((KEY in g.blocks) == expect, f"ordinary newcomers: {n} names, one every {gap}s -> hold {expect}")
# made-up names are spotted sooner: 6 keyboard names in a few minutes start it, 6 ordinary ones never do
g, _ = run([kbname() for _ in range(6)], 40); check(KEY in g.blocks, "6 keyboard-mashed names start the hold")
g, _ = run([ordinary(i) for i in range(6)], 40); check(KEY not in g.blocks, "6 ordinary newcomers never start it")
g, _ = run([ordinary(i) for i in range(11)], 40); check(KEY not in g.blocks, "11 ordinary newcomers in minutes is below the line")

# 2. Name length and symbols: every length a mashed name can have, and each symbol on its own
for n in range(7, 17):
    check(sg.keyboard_name(kbname(n)), f"a keyboard name of {n} characters is spotted")
for ch in SYM:
    check(sg.keyboard_name("AB12" + ch + "CD34"), f"keyboard name with {ch!r} is spotted")
check(not sg.keyboard_name("Ola Tester"), "an ordinary name is never a keyboard name")
check(not sg.keyboard_name("Q1ABC-V4"), "a callsign-style name is not a keyboard name")
check(not sg.capsep_name("Q1ABC-V4") and not sg.capsep_name("Q0XYZ/P"), "callsign-style names are not made up either")
check(sg.capsep_name("Q4-Z7K_92A"), "capitals and digits with separators count as made up")

# 3. Sleeper: warmed up for an hour through a quiet route, then used during a flood
g, m = base()
for k in range(3): m.add("Quiet Newbie", "hello all testing my node", ["6E", "9D"], ago=3900 - 1300 * k)
g.poll_once(); g.decide()
check(g.is_known("Quiet Newbie"), "the sleeper earned the known pass")
for i in range(14): m.add(kbname(), f"flood line {i}", ["C4", "9D"], ago=40 + 20 * (13 - i))
g.poll_once(); g.decide()
check(KEY in g.blocks, "the flood started the hold")
g.cfg["flood_recent_known"] = True
g.last_sync = 0; g.sync_pending = True; g.poll_once()   # openHop is given the shorter list
check(g.block_matches(g.blocks[KEY], ev("Quiet Newbie")), "a name known for under half an hour is held with new names during the flood")
check(not g.block_matches(g.blocks[KEY], ev("Regular 3")), "someone known for days passes")
check("Quiet Newbie" not in g.known_list() and "Regular 3" in g.known_list(), "the recently known name waits out the hold, the regular does not")
g.cfg["flood_recent_known"] = False
g.last_sync = 0; g.sync_pending = True; g.poll_once()
check(not g.block_matches(g.blocks[KEY], ev("Quiet Newbie")), "with that setting off the old behaviour is back")

# 4. The scope reaches openHop: the real rule starts at the flooded repeater and nothing else
g, _ = run([kbname() for _ in range(14)], 40)
b = g.blocks[KEY]
rules = [r for r in g.build_rules() if "newnames" in r.get("name", "")]
check(b.get("via") == ["C4"] and rules, "scoped to one repeater")
check(all(any(c.get("field") == "path_hashes" for c in r["if"]["all"]) for r in rules), "every new-names rule names the entry repeater")
check(not g.block_matches(b, ev("Fresh Newcomer", "6E")) and g.block_matches(b, ev("Fresh Newcomer", "C4")), "a newcomer elsewhere passes, one through it is held")
# spread across many repeaters: the whole channel, as before
g, _ = run([kbname() for _ in range(14)], 40, hop=lambda i: "%02X" % (16 + i))
rules = [r for r in g.build_rules() if "newnames" in r.get("name", "")]
check(g.blocks.get(KEY) is not None and not g.blocks[KEY].get("via") and rules, "a flood from many repeaters holds the whole channel")

# 5. Look-alike symbols in the standing junk holds
g, _ = base(); g.cfg["symbol_junk"] = True; g.decide()
jb = g.blocks.get("junk:symbols")
check(jb is not None, "the standing junk hold exists")
for nm in ["Q$Y8BB1UM", "Q\uff04Y8BB1UM", "Q\ufe69Y8BB1UM", "Q\uff1aY8BB1UM", "Q\uff0aY8BB1UM"]:
    check(g.block_matches(jb, ev(nm, text="plain words here")), f"junk name {nm!r} is held")
for tx in ["{{{}}}~~~", "\uff5b\uff5b\uff5d\uff5d", "\ufe5b\ufe5c"]:
    check(g.block_matches(jb, ev("Some Newcomer", text=tx)), f"junk text {tx!r} is held")
check(not g.block_matches(jb, ev("Regular 3", text="\uff5b\uff5d")), "a known person is not held by junk")
check(not g.block_matches(jb, ev("Ola Tester", text="an ordinary message, with punctuation: yes!")), "ordinary text is not held")
names = [r["if"]["all"][-1].get("value") for r in g.build_rules() if "junk:symbols" in r.get("name", "")]
check("\uff04" in names or any("\uff04" in str(r) for r in g.build_rules() if "junk:symbols" in r.get("name", "")), "the look-alike twins are written to openHop")

# 6. Never worse for genuine people: ordinary newcomers, callsigns and known names are never made-up
for nm in ["Ola Tester", "Pip 2", "Q0XYZ", "Q1ABC-V4", "Sol Example (Kent)", "Dave Q2XYZ"]:
    e = ev(nm)
    check(not sg.made_up_name(e), f"{nm!r} does not count as a made-up name")

# 7. The repeater after the entry repeater is counted on stopped flood packets (counts only), and shown once there are enough
import json, importlib
g3 = guard(mock(), floodguard=True); g3.rule_ids["flood:limit"] = 4242
now = time.time()
def pk(i, path):
    return {"timestamp": now - 600 + i, "length": 60, "route": 1, "type": 5, "original_path": json.dumps(path),
            "drop_reason": "Policy blocked packet (rule 4242)", "transmitted": False, "rssi": -90}
for i in range(15): g3.fg_observe(pk(i, ["9A", "31", "2F"]))
for i in range(10): g3.fg_observe(pk(30 + i, ["9A", "77", "2F"]))
for i in range(3): g3.fg_observe(pk(60 + i, ["B2", "2F", "11"]))
fs = {x["hop"]: x for x in g3.metrics()["flood_sources"]}
check(fs["9A"]["next"][0] == {"hop": "31", "share": 60} and fs["9A"]["next"][1]["hop"] == "77", "next repeater counted and ranked: %s" % fs["9A"]["next"])
check(fs["B2"]["next"] == [], "a few packets are not enough to show a next repeater")
check(not any("sender" in k or "lat" in k for k in fs["9A"]), "counts only: no sender or place in the entry")
# 8. A hold says why it is still there
g, _ = run([kbname() for _ in range(14)], 40)
check("Renewed because a new name arrived" in (g.blocks[KEY].get("still") or ""), "the hold says why it is still there: %s" % g.blocks[KEY].get("still"))

print(f"testmutation680: {ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
