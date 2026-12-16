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

# ---- Replay Watch: the kind of packet and the channel tag when there is no readable sender ----
g = mk(replay_watch=True)
def pk(h, ts, ptype, payload="ab" + "cd" * 20, path=("7e", "81")):
    return {"packet_hash": h, "timestamp": ts, "payload": payload, "original_path": json.dumps(list(path)), "is_duplicate": False, "type": ptype}
t0 = time.time() - 40 * 3600
for ptype, h in ((2, "aa11bb22cc33dd44"), (0, "bb11bb22cc33dd44"), (5, "cc11bb22cc33dd44"), (6, "dd11bb22cc33dd44")):
    g._rw_packet(pk(h, t0, ptype), ptype)
    g._rw_packet(pk(h, t0 + 20 * 3600, ptype), ptype)
latest = g.replay_watch_status()["latest"]
by = {x["ptype"]: x for x in latest}
check(set(by) == {2, 0, 5, 6}, "every flagged packet carries its packet type: %s" % sorted(by))
check(by[2].get("sender") is None and by[2].get("tag") is None, "a direct message has no sender and no channel tag")
check(by[5].get("tag") == "AB" and by[6].get("tag") == "AB", "channel messages and channel data carry the channel's tag (first payload byte)")
check(by[5].get("sender") is None, "a channel with no key gives no sender, only the tag")
check(all(isinstance(x.get("hops"), int) for x in latest), "hop counts still carried")
# the evidence log record carries the new fields and no more than before plus these
check(g.rw_flags[-1].get("ptype") is not None, "the stored flag keeps the packet type")
before = (dict(g.blocks), dict(g.allow_senders))
g.replay_watch_status()
check((dict(g.blocks), dict(g.allow_senders)) == before, "reporting it changes nothing")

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
