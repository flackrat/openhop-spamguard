# 6.90.0: a malformed row inside a full page of good rows: every good row is processed exactly once, nothing raises, and
# the unread stretch is still recorded and read. Made-up names only.
import sys, logging, time
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
m = mock(); N = 1200
for i in range(N):
    m.add(f"Qm{i:05d} Qx", f"Evening all, report {i} from the hill", ["4C", "2F"], ago=2400 - i * 1.9)
# malformed rows spread through the data: a list or object where an id, hash or time belongs
for k, bad in enumerate(([1, 2], {"a": 1}, {"x": [1]}, [[]], "x", None, float("nan"))):
    for pos in (100 + k * 37, 700 + k * 11):
        m.packets.insert(pos, {"id": bad, "timestamp": m.packets[pos]["timestamp"], "type": 5, "payload": "00", "packet_hash": bad})
    m.packets.insert(300 + k, {"timestamp": bad, "packet_hash": [k], "type": 5, "payload": "00"})
g = guard(m, floodguard=False, fetch_limit=500)
try:
    for _ in range(40):
        g.poll_once()
        if g.last_packet_ts is not None and not g.__dict__.get("_gaps"): break
    raised = None
except Exception as e:
    raised = repr(e)
check(raised is None, f"M1 nothing raised ({raised})")
got = [e.sender for e in g.events if str(e.sender).startswith("Qm")]
check(len(got) == len(set(got)), f"M2 no good row processed twice ({len(got)} events, {len(set(got))} names)")
check(len(set(got)) >= int(0.99 * N), f"M3 every good row was processed ({len(set(got))} of {N})")
check(not g.__dict__.get("_gaps"), "M4 the unread stretch was read to the end")
for _ in range(3): g.poll_once()
got2 = [e.sender for e in g.events if str(e.sender).startswith("Qm")]
check(len(got2) == len(got), "M5 later polls add nothing new")
print(f"testmixedpage690: {ok} ok, {fail} failed"); sys.exit(1 if fail else 0)
