# Red team: very large numbers of unique names, fingerprints and channels must not grow state without limit.
# Made-up names only.
import time, logging, random
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
rnd = random.Random(3)
def nn(): return "".join(rnd.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(10))
m = mock(); g = guard(m, floodguard=False); g.apply_settings({"mode": "protect"})
t0 = time.time()
for r in range(6):
    for i in range(1500): m.add(nn(), f"{nn()} {nn()} unique line", ["%02X" % rnd.randrange(256), "9D"], ago=1500 - r * 200 + i * 0.1)
    g.poll_once(); g.decide()
took = time.time() - t0
check(took < 120, "9000 unique names and messages are handled in a sensible time (%.1f s)" % took)
check(len(g.events) <= g.EVENTS_MAX, "recent events stay at their ceiling (%d)" % len(g.events))
check(len(g.known) <= 20000, "remembered people stay bounded (%d)" % len(g.known))
check(len(g.blocks) <= len(g.events) // 2 + 100, "holds stay in proportion to what was read, and expire (%d from %d messages)" % (len(g.blocks), len(g.events)))
check(len(g._build_main()) <= g.rule_ceiling(), "and the rules written to openHop stay under their ceiling")
check(len(g.activity) <= 500, "Activity stays bounded (%d)" % len(g.activity))
import json
size = len(json.dumps({"known": g.known, "blocks": g.blocks}, default=str))
check(size < 8_000_000, "what would be saved stays small (%.1f MB)" % (size / 1e6))
print(f"testresourcebounds679: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
