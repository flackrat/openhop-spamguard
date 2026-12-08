# The red team's pass rule (6.66.0): every genuine group counts, forwarded alerts and net check-ins may never be
# stopped, newcomers only by design (lockdown or a shared-code hold during an attack), and an empty group fails.
from redteam_verdict import checks
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
def g(**over):
    base = {"genuine-regular": {"sent": 1000, "dropped": 10}, "genuine-newcomer": {"sent": 8, "dropped": 5},
            "genuine-net check-in": {"sent": 24, "dropped": 0}, "genuine-forwarded alert": {"sent": 4, "dropped": 0}}
    base.update(over); return base
def passed(*a): return all(checks(*a)[0].values())
check(passed(98, g(), 0, 200, 300), "a normal run passes, with newcomers held by design")
check(not passed(98, g(**{"genuine-forwarded alert": {"sent": 4, "dropped": 1}}), 0, 200, 300), "one stopped forwarded alert fails")
check(not passed(98, g(), 1, 200, 300), "a newcomer stopped other than by design fails")
check(not passed(98, g(**{"genuine-newcomer": {"sent": 0, "dropped": 0}}), 0, 200, 300), "an empty genuine group fails")
check(not passed(98, g(**{"genuine-net check-in": {"sent": 24, "dropped": 1}}), 0, 200, 300), "a stopped net check-in fails")
check(not passed(98, g(**{"genuine-regular": {"sent": 100, "dropped": 4}}), 0, 200, 300), "regulars above 3% fail")
check(not passed(89, g(), 0, 200, 300), "spam below 90% fails")
check(not passed(98, g(), 0, 301, 300), "more rules than the ceiling fails")
print(f"{ok} passed, {fail} failed")
import sys; sys.exit(1 if fail else 0)
