# 6.66.0: Experimental settings write to the evidence log when they change what happens: at most one record an hour
# per setting and kind of action, carrying the count since the last one, and the rest on a clean stop. Nothing is
# written with the evidence log off. Made-up names and codes only.
import json, tempfile, time, logging
from harness import *
logging.disable(logging.WARNING)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
def recs(g):
    g.evidence.flush(force=True)
    out = g.evidence.export(7, False)
    text = out if isinstance(out, str) else out.decode() if isinstance(out, bytes) else "\n".join(json.dumps(r) for r in out)
    return [r for r in (json.loads(l) for l in text.splitlines() if l.strip().startswith("{")) if r.get("type") == "experimental"]
def sync(g): g.last_sync = 0; g.sync_pending = True; g.poll_once()

# the counter: first action written at once, the next within the hour only counted, the rest written on a clean stop
m = mock(); g = guard(m, floodguard=False, evidence_log=True, evidence_dir=tempfile.mkdtemp(prefix="sgtest-xl-"))
T = time.time()
g._exp("punct_names", "test action", now=T)
for i in range(4): g._exp("punct_names", "test action", now=T + 60 + i)
r = recs(g); check(len(r) == 1 and r[0]["n"] == 1 and r[0]["setting"] == "punct_names", "first action written at once: %s" % r)
g._exp("punct_names", "test action", now=T + 3700)
r = recs(g); check(len(r) == 2 and r[1]["n"] == 5, "an hour later, one record with the count since: %s" % r[-1:])
g._exp("punct_names", "test action", now=T + 3800); g._exp("punct_names", "test action", now=T + 3900)
g._save_state(force=True, final=True)
r = recs(g); check(len(r) == 3 and r[2]["n"] == 2, "a clean stop writes what was left: %s" % r[-1:])
g._exp("newcomer_relief", "x", ref="Pat", now=T); g._exp("newcomer_relief", "x", ref="Pat", now=T + 4000)
check(sum(1 for x in recs(g) if x["setting"] == "newcomer_relief") == 1, "one thing (a name, a block) counts once")
check(all(set(x) <= {"type", "setting", "did", "n", "since", "ts", "v", "t"} for x in recs(g)), "records hold counts only: no names, texts or routes")

# off: nothing written
m = mock(); g = guard(m, floodguard=False, evidence_log=False)
g._exp("punct_names", "test action"); check(not getattr(g, "_exp_acts", None), "with the evidence log off nothing is kept")
print(f"{ok} passed, {fail} failed")
import sys; sys.exit(1 if fail else 0)
