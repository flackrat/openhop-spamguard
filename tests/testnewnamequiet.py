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
def scene(newest_ago):
    m = mock(); g = guard(m, floodguard=False); g.apply_settings({"mode": "protect"})
    t = time.time()
    for r in REG + [f"Regular {i}" for i in range(20)]: g.known[r] = [t - 12 * 86400, t - 3600, 40]
    for i in range(4):
        for k in range(2): m.add(REG[i], f"chat number {i}-{k} about the weather", ["6E", "2F"], ago=1700 - 20 * i - k)
    for i in range(14): m.add(nn(), f"made-up line {i}", ["C4", "9D", "E1"], ago=newest_ago + 50 * (13 - i))
    g.poll_once(); g.poll_once(); g.decide()
    return g
g = scene(60)
b = g.blocks.get("newnames:Public")
check(b is not None, "a flood still going: held")
check(b and 900 < b["expires"] - time.time() <= 1260, "for about 20 minutes, not an hour")
check("newnames:Public" not in scene(700).blocks, "the flood stopped over 10 minutes ago: nothing new is held")
print(f"testnewnamequiet: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
