# The new-names hold lists a repeater only if it carries a real share of the new names (6.81.0): one flood plus a
# few genuine first-timers elsewhere must not spread the hold. Made-up values only.
import time, logging
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
g = guard(mock(), floodguard=False)
t = time.time()
def evs(spec):
    out = []; n = 0
    for hop, count in spec.items():
        for _ in range(count):
            n += 1; out.append(sg.Event(t - n, [hop, "9D"], f"Qz{n:03d} Fresh", f"hello number {n}", "Public"))
    return out
def via(spec):
    e = evs(spec); return g._newname_entries(e, {x.sender for x in e})
check(via({"C4": 14, "A1": 2, "E6": 2}) == ["C4"], "one flood and a few first-timers elsewhere: only the flooded repeater")
check(via({"C4": 14, "A1": 1}) == ["C4"], "a single first-timer elsewhere is ignored")
check(via({"C4": 10, "D5": 10, "A1": 2}) == ["C4", "D5"], "two simultaneous floods are both listed, a straggler is not")
check(via({"C4": 9, "D5": 8, "E6": 7}) == ["C4", "D5", "E6"], "three real floods of similar size are all listed")
check(via({h: 3 for h in ("A1", "B2", "C3", "D4", "E5", "F6")}) == [], "spread evenly over many repeaters: the whole channel, as before")
check(via({"C4": 1, "D5": 1, "E6": 1}) == [], "one name each is never a repeater")
print(f"testvia681: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
