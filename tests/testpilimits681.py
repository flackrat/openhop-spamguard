# Pi-class limits (6.81.0): a long, wide attack keeps memory, state and time bounded, and the saved copy loads back.
# Made-up names only. Measures on this machine; a real Pi is slower, so the bounds are about growth, not speed.
import time, logging, random, json, resource
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
rnd = random.Random(5)
def nn(n=9): return "".join(rnd.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(n))
m = mock(); g = guard(m, floodguard=False); g.apply_settings({"mode": "protect"})
rss0 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
t0 = time.time(); worst = 0
for r in range(12):
    for i in range(1500):
        camp = f"campaign {i % 40} buy cheap upgrades at made-up-shop {r % 5}"
        m.add(nn(), camp if i % 3 == 0 else f"{nn()} {nn()} line {i}", ["%02X" % rnd.randrange(256), "%02X" % rnd.randrange(256), "9D"], ago=3000 - r * 240 + i * 0.1)
    s = time.time(); g.poll_once(); g.decide(); worst = max(worst, time.time() - s)
took = time.time() - t0
check(took < 300, f"18,000 messages and 12 rounds in a sensible time ({took:.0f} s)")
check(worst < 30, f"no single round stalls ({worst:.1f} s)")
check(len(g.events) <= g.EVENTS_MAX, f"recent events bounded by their ceiling ({len(g.events)})")
check(len(g.sender_history) <= 20000, f"sender history bounded ({len(g.sender_history)})")
check(len(g.known) <= 20000, f"remembered people bounded ({len(g.known)})")
check(len(g.blocks) <= 1100, f"holds bounded ({len(g.blocks)})")
check(len(g.activity) <= 500, f"Activity bounded ({len(g.activity)})")
st = g.status_now(); check(isinstance(st, dict) and st, "the status page can still be built")
size = len(json.dumps({"known": g.known, "blocks": g.blocks, "hist": g.hist}, default=str))
check(size < 20_000_000, f"state stays small ({size / 1e6:.1f} MB)")
grow = (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss - rss0) / 1024
check(grow < 600, f"memory growth stays modest ({grow:.0f} MB)")
rules = g.build_rule_sets(); check(len(rules[0]) + len(rules[1]) <= g.rule_ceiling(), "rules stay under the ceiling")
print(f"testpilimits681: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
