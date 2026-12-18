# Pinned baseline for name-age logic (6.81.0). The recent-known-names setting wrongly held 27.8% of regulars with
# a one-day rule and 4.5% at ten messages and 30 minutes; redteam.py's 3% limit is what catches it. This pins the
# choices that keep it passing.
import logging
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
g = guard(mock(), floodguard=False)
check(g.cfg.get("flood_recent_known") is False, "recent-known names are opt-in")
check(g.NEWNAME_SEASONED_MSGS == 6 and g.NEWNAME_SEASONED_SECONDS == 1800, "seasoned means 6 messages and 30 minutes")
check(g.cfg.get("newname_flood_names") == 12 and g.cfg.get("newname_flood_minutes") == 30, "12 new names in 30 minutes")
check(g.NEWNAME_SLOW_SPAN == 7200, "slow window is two hours")
print(f"testbaseline681: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
