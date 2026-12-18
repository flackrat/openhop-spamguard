# 6.82.0: the "Short automatic lockdown" switch covers every automatic lockdown (including the one for the same message
# sent under many names with only its letters changed), and the new-names note is written once while a hold settles.
import time, logging, random
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
rnd = random.Random(3)
def nn(): return "".join(rnd.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(9))
BASE = "the quick brown fox jumps over the lazy dog every single day"
def flip(i): return "".join(ch.upper() if (j + i) % 3 == 0 else ch for j, ch in enumerate(BASE))
def run(auto):
    m = mock(); g = guard(m, floodguard=False, known_min_msgs=3); g.apply_settings({"mode": "protect", "auto_lockdown": auto})
    t = time.time()
    for i in range(6): g.known[f"Old {i}"] = [t - 12 * 86400, t - 3600, 60]
    for i in range(5): m.add(nn(), flip(i), ["C%d" % i, "9D"], ago=40 - i)
    g.poll_once(); g.poll_once(); g.decide(); g.decide()
    return g
check("lockdown" in run(True).blocks, "with the switch on, the changed-letters flood starts a lockdown")
check("lockdown" not in run(False).blocks, "with the switch off, no automatic lockdown starts")
# the new-names note: written once even if the hold is rebuilt within minutes
m = mock(); g = guard(m, floodguard=False, known_min_msgs=3); g.apply_settings({"mode": "protect"})
t = time.time()
for i in range(6): g.known[f"Old {i}"] = [t - 12 * 86400, t - 3600, 60]
for i in range(30): m.add(nn(), " ".join(nn() for _ in range(5)), ["C4", "9D", "E1"], ago=60 + 20 * (29 - i))
g.poll_once(); g.poll_once(); g.decide()
for _ in range(5):
    g.blocks.pop("newnames:Public", None); g.decide()
n = sum(1 for x in g.activity if "Flood of new names" in x.get("msg", "") and "held for 20 minutes" in x.get("msg", ""))
check(n <= 1, f"the hold note is written once, not on every rebuild ({n})")
print(f"testlockdownswitch682: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
