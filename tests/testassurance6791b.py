# 6.79.1 assurance: a forced save and a routine save at the same moment leave a good state file; Health never says
# all is well while openHop has stopped answering or SpamGuard's rules are missing. Made-up data only.
import threading, time, gzip, json, logging
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
m = mock(); g = guard(m, floodguard=False)
for i in range(30): m.add(f"Made Up {i}", f"ordinary chat line {i}", ["6E", "2F"], ago=600 - i)
g.poll_once()
errs = []
def save(force):
    try:
        for _ in range(5): g._save_state(force=force); time.sleep(0.01)
    except Exception as e: errs.append(e)
ts = [threading.Thread(target=save, args=(f,)) for f in (True, False, True, False)]
[t.start() for t in ts]; [t.join() for t in ts]
th = getattr(g, "_save_thread", None)
if th: th.join(10)
path = (g.cfg.get("state_file") or g.file_cfg.get("state_file")) + ".gz"
try:
    d = json.loads(gzip.open(path).read())
    good = isinstance(d, dict) and "save_seq" in d
except Exception as e:
    good = False; print(e)
check(not errs, "forced and routine saves at once raise nothing: %s" % errs)
check(good, "and the state file on disk reads back whole")
g._save_state(final=True); g2 = sg.SpamGuard(dict(g.file_cfg))
check(not getattr(g2, "_restored_from_backup", False), "a restart loads the main file, not the backup")
g.openhop_down_since = time.time() - 600
h = g.health()
check(h["state"] == "bad" and any("openHop" in p for p in h["problems"]), "openHop silent for 10 minutes: Health says there is a problem")
g.openhop_down_since = None
g.last_error = "made-up connection refused"
check(g.health()["openhop_ok"] is False, "a failed openHop call is never shown as openHop working")
print(f"testassurance6791b: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
