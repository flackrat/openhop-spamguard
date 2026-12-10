# 6.70.0: the seeds runner's judge is fed broken output to prove each check fires, and the good output to prove it passes.
from redteam_seedjudge import judge, PINNED
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
GOOD = [f"ok check {i}" for i in range(6)] + [f"FAIL {PINNED}", "FAIL: the run did not pass"]
check(judge("11", GOOD, 1)[0], "the pinned outcome (one expected failure, exit 1) passes")
check(not judge("11", GOOD[:3], 1)[0] and "only 3 checks" in judge("11", GOOD[:3], 1)[1], "too few checks reported fails")
check(not judge("11", [], 1)[0], "no output at all fails")
check(not judge("11", GOOD + ["Traceback (most recent call last):"], 1)[0], "a traceback fails")
check(not judge("11", GOOD + ["Exception: boom"], 1)[0], "an exception line fails")
check(not judge("11", GOOD, 2)[0] and not judge("11", GOOD, -9)[0] and not judge("11", GOOD, 124)[0], "a crash, a kill or a timeout exit fails")
BETTER = [f"ok check {i}" for i in range(8)]
r = judge("23", BETTER, 0)
check(not r[0] and "better" in r[1], "an outcome that got better is reported so the pin is updated: %s" % r[1])
WORSE = [f"ok check {i}" for i in range(5)] + [f"FAIL {PINNED}", "FAIL regulars wrongly stopped 3% or less"]
r = judge("23", WORSE, 1)
check(not r[0] and "outcome changed" in r[1], "a new failure beside the pinned one fails: %s" % r[1])
OTHER = [f"ok check {i}" for i in range(7)] + ["FAIL spam stopped 90% or more"]
check(not judge("23", OTHER, 1)[0], "a different single failure instead of the pinned one fails")
EXIT0 = [f"ok check {i}" for i in range(6)] + [f"FAIL {PINNED}"]
check(judge("11", EXIT0, 0)[0], "the pinned failure with exit 0 still counts as the pinned outcome")
check(judge("11", GOOD, 1, pinned="a different pin")[0] is False, "a different pin does not match")
print(f"{ok} passed, {fail} failed")
import sys; sys.exit(1 if fail else 0)
