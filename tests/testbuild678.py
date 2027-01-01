# 6.78.0 (server side): Replay Watch says what kind of packet it was when no sender can be read, the live page reuses the
# slow chart totals for 15 seconds while everything else gets a fresh picture, and nothing here changes a decision.
# Made-up bytes and names only.
import os, sys, time, json, logging
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
def mk(**o):
    return guard(mock(), floodguard=False, **o)

# ---- the live page reuses the chart totals briefly, other callers always get a fresh picture ----
g = mk()
n = {"calls": 0}
real = g.metrics
def counted():
    n["calls"] += 1
    return real()
g.metrics = counted
g.status(); g.status()
check(n["calls"] == 2, "status() always works the totals out afresh (tests, replay): %d" % n["calls"])
n["calls"] = 0
g.status_now(); g.status_now(); g.status_now()
check(n["calls"] == 1, "three quick page refreshes work the totals out once: %d" % n["calls"])
g._metrics_cache = (time.monotonic() - 16, g._metrics_cache[1])
g.status_now()
check(n["calls"] == 2, "after 15 seconds the totals are worked out again: %d" % n["calls"])
check(g.status_now().get("metrics") is not None, "the page data still carries the totals")
check(getattr(g, "_status_live", None) is False, "the live flag is cleared after each build")
# a failing build still clears the flag
g2 = mk()
def boom(): raise RuntimeError("fails")
g2.analyse = boom
try:
    g2.status_now()
except Exception:
    pass
check(g2._status_live is False, "the live flag is cleared even if building the page data fails")

print(f"testbuild678: {ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
