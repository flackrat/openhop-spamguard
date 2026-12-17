# New-names hold ends soon after the flood stops, so newcomers arriving later aren't kept waiting. Made-up names only.
import time, logging, random
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
REG = ["Ada Test", "Ben Sample", "Cy Made-up", "Di Pretend"]
rnd = random.Random(5)
def nn(): return "".join(rnd.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(9))
def scene(newest_ago, hop=lambda i: "C4"):
    m = mock(); g = guard(m, floodguard=False); g.apply_settings({"mode": "protect"})
    t = time.time()
    for r in REG + [f"Regular {i}" for i in range(20)]: g.known[r] = [t - 12 * 86400, t - 3600, 40]
    for i in range(4):
        for k in range(2): m.add(REG[i], f"chat number {i}-{k} about the weather", ["6E", "2F"], ago=1700 - 20 * i - k)
    for i in range(14): m.add(nn(), f"made-up line {i}", [hop(i), "9D", "E1"], ago=newest_ago + 50 * (13 - i))
    g.poll_once(); g.poll_once(); g.decide()
    return g
g = scene(60)
b = g.blocks.get("newnames:Public")
check(b is not None, "a flood still going: held")
check(b and 900 < b["expires"] - time.time() <= 1260, "for about 20 minutes, not an hour")
check("newnames:Public" not in scene(700).blocks, "the flood stopped over 10 minutes ago: nothing new is held")
check(b and b.get("via") == ["C4"], "it notes the repeater the new names came in through: %s" % (b or {}).get("via"))
ev = lambda name, hop: sg.Event(time.time(), [hop, "AA"], name, "hello there", "Public")
check(not g.block_matches(b, ev("newcomer one", "6E")), "a newcomer through another repeater passes")
check(g.block_matches(b, ev("newcomer two", "C4")), "a newcomer through that repeater is held")
g2 = scene(60, hop=lambda i: "%02X" % (16 + i))
b2 = g2.blocks.get("newnames:Public")
check(b2 is not None and not b2.get("via"), "new names spread over many repeaters: the whole channel is held, as before")
# Several detection cycles on the same flood give one note, not one per cycle; a change of scope gives one more.
g3 = scene(60)
n0 = sum(1 for n in g3.activity if "Flood of new names" in n.get("msg", str(n))) if True else None
for _ in range(5): g3.decide()
n1 = sum(1 for n in g3.activity if "Flood of new names" in n.get("msg", str(n))) if True else None
check(n0 is not None and n1 == n0 and n0 == 1, "five more cycles on the same flood add no more Activity notes (%s then %s)" % (n0, n1))
# A change of where the new names come in gives exactly one more note.
for e in list(g3.events)[-14:]:
    pass
b3 = g3.blocks["newnames:Public"]; b3["via"] = ["ZZ"]
g3.decide(); g3.decide()
n2 = sum(1 for n in g3.activity if "Flood of new names" in n.get("msg", ""))
check(n2 == n1 + 1, "a change of scope adds one note, not one per cycle (%s then %s)" % (n1, n2))
print(f"testnewnamequiet: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
