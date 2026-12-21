# 6.90.0: the page says when older packets cannot be confirmed complete, and a retired setting that the config file still
# names is told about once, not at every start. Made-up values only.
import sys, logging, time
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
m = mock(); g = guard(m, floodguard=False)
check(g.health()["catch_up"]["stalled"] == 0, "Z1 nothing stalled to begin with")
now = time.time()
g.__dict__["_gaps"] = [[now - 600, now - 60, g.BACKLOG_TRIES], [now - 900, now - 700, 2]]
cu = g.health()["catch_up"]
check(cu["waiting"] == 2 and cu["stalled"] == 1, f"Z2 one stretch has failed for a long time ({cu})")
ui = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ui.html")).read()
check("Can't confirm older packets are complete" in ui and "cu.stalled" in ui, "Z3 the page has the line")
# a retired setting named in the config file: noted at the first start only
cfg = dict(g.file_cfg); cfg["machine_block"] = "all"
g1 = sg.SpamGuard(dict(cfg))
n1 = [a for a in g1.activity if "Retired and switched off" in str(a)]
check(len(n1) == 1, f"Z4 the first start tells you once ({len(n1)})")
g1._save_state(force=True)
g2 = sg.SpamGuard(dict(cfg))
n2 = [a for a in g2.activity if "Retired and switched off" in str(a)]
check(len(n2) <= len(n1) and g2.__dict__.get("_retired_noted") == {"machine_block"}, f"Z5 the next start does not add it again ({len(n2)}, {g2.__dict__.get('_retired_noted')})")
g2.note("marker")
before = len([a for a in g2.activity if "Retired and switched off" in str(a)])
g2.rebuild_cfg()
check(len([a for a in g2.activity if "Retired and switched off" in str(a)]) == before, "Z6 rebuilding the settings does not repeat it")
import harness as _h
check(callable(getattr(_h, "clear_of_midnight", None)) and (time.time() % 86400 >= 120 and 86400 - time.time() % 86400 >= 120), "Z7 tests start clear of the day boundary")
print(f"testsmall690: {ok} ok, {fail} failed"); sys.exit(1 if fail else 0)
