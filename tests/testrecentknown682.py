# 6.82.0: with the opt-in "recently known names count as new during a flood" setting, an established repeater and a
# repeater that has only just appeared are treated the same; people known for a week always pass. Made-up names.
import time, logging, random
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
rnd = random.Random(31)
def nn(): return "".join(rnd.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(9))
def run(flood_hop):
    m = mock(); g = guard(m, floodguard=False, known_min_msgs=3); g.apply_settings({"mode": "protect", "flood_recent_known": True})
    t = time.time()
    for i in range(6): g.known[f"Old {i}"] = [t - 12 * 86400, t - 3600, 60]
    for i in range(3): g.known[f"Fresh {i}"] = [t - 900, t - 120, 3]     # known only for fifteen minutes
    for i in range(4):
        for k in range(3): m.add(f"Old {i}", f"chat {i}-{k} about the weather", ["6E", "2F"], ago=1700 - 20 * i - k)
    for i in range(26): m.add(nn(), " ".join(nn() for _ in range(5)), [flood_hop, "9D", "E1"], ago=60 + 30 * (25 - i))
    g.poll_once(); g.poll_once(); g.decide(); g.decide()
    ev = lambda n: sg.Event(time.time(), [flood_hop, "AA"], n, "hello there", "Public")
    held = lambda n: any(g.block_matches(b, ev(n)) for b in g.blocks.values())
    return g, held
for label, hop in (("established repeater", "6E"), ("new repeater", "ZZ")):
    g, held = run(hop)
    check(bool(g.blocks), f"{label}: the flood is held")
    check(not any(held(f"Old {i}") for i in range(6)), f"{label}: people known for a week pass")
res = {}
for label, hop in (("established", "6E"), ("new", "ZZ")):
    g, held = run(hop); res[label] = tuple(held(f"Fresh {i}") for i in range(3))
check(res["established"] == res["new"], f"recently known names are treated the same on both kinds of repeater ({res})")
print(f"testrecentknown682: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
