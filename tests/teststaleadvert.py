# 6.66.0: an advert route older than the 14-day window no longer counts as current evidence for the map, in the
# candidates, the names and the neighbour set, the same window code_share uses for repeaters heard here. Old routes
# are kept, not deleted. Made-up keys and codes only.
import time, logging
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
now = time.time()
CODE = "AB"; KA = CODE + "1" * 62; KB = CODE + "2" * 62
def world(kb_age_days):
    g = guard(mock())
    g.node_ids[KA] = now - 100; g.node_first[KA] = now - 30 * 86400
    g.repeaters = {"ts": now, "list": [{"key": KA, "name": "Hill", "lat": 40.0, "lon": -96.0, "seen": now - 100}]}
    g.adv_routes[KB + "|ZZ"] = [4, now - kb_age_days * 86400, 40.1, -96.1, "Old"]
    g._adv_stamp += 1
    return g
def attr(g):
    e = {"code": CODE, "kind": "id", "exact": 5, "d7": 5, "first": now - 5 * 86400, "last": now - 3600, "key": KA,
         "shared": g.code_share(CODE, KA)}
    return g.attribution(e, ["ZZ"])
g = world(90)
cc = g.code_check(CODE, ["ZZ"])
check(attr(g)["state"] != "confirmed", "a 90-day-old route for another repeater never confirms this one")
check(cc["same"] == 1 and KB[:8] not in str(cc["names"]), f"and it is not counted as a candidate or a name: {cc['same']} {cc['names']}")
check(KB + "|ZZ" in g.adv_routes, "the old route is kept, not deleted")
g = world(13)
cc = g.code_check(CODE, ["ZZ"])
check(cc["same"] == 2 and attr(g)["state"] != "confirmed", f"a 13-day-old route still counts: the window is respected, not shortened ({cc['same']}, {attr(g)['state']})")
# the neighbour set is cached; it stops counting a route once it crosses 14 days, with no new advert
g = world(13.99)
check("ZZ" in g.adv_neighbours()["nb"].get(KB, set()), "counted just inside the window")
real = time.time
try:
    sg.time.time = lambda: real() + 2 * 3600   # two hours later: the route is now past 14 days
    check("ZZ" not in g.adv_neighbours()["nb"].get(KB, set()), "the cached neighbour set drops it once it is too old")
finally:
    sg.time.time = real
print(f"{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
