# 6.83.0: trust through its whole life: simultaneous marks and undos from several threads, a damaged saved copy, a
# restart, and per-channel scope kept after compaction. Made-up names.
import logging, threading, os, time
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
m = mock(); g = guard(m, floodguard=False); g.apply_settings({"mode": "protect"})
CH = ["Public", "Second", "Third"]
g.cfg["channels"] = list(dict.fromkeys(list(g.cfg["channels"]) + CH))
NAMES = [f"\u0405tu\u0415Q{i}{i}" for i in range(12)]
def mark(n, ch, pk, v="not_spam"):
    return g.give_verdict({"verdict": v, "sender": n, "text": "evening all", "path": ["07"], "packet": pk, "channel": ch, "status": "genuine", "confirm": True})
errs = []
def worker(k):
    try:
        for r in range(15):
            n = NAMES[(k + r) % len(NAMES)]; ch = CH[(k + r) % 3]
            mark(n, ch, f"w{k}-{r}")
            if r % 3 == 0: mark(n, ch, f"w{k}-{r}", v="none")
    except Exception as e: errs.append(repr(e))
ts = [threading.Thread(target=worker, args=(k,)) for k in range(6)]
[t.start() for t in ts]; [t.join() for t in ts]
check(not errs, f"T1 simultaneous marks and undos raise nothing {errs[:1]}")
# whatever the order, every trust entry is for a real channel, a real name, and never global by accident
bad = [n for n, d in g.trust_on.items() if n not in NAMES or any(c not in CH for c in d)]
check(not bad, "T2 trust entries only name channels that were used")
check(not any(n in g.allow_senders for n in NAMES), "T3 per-channel trust never became global")
# a settled state for the rest of the test
for n in NAMES: g.trust_on.pop(n, None)
for i, n in enumerate(NAMES[:6]): mark(n, CH[i % 3], f"s{i}")
want = {n: CH[i % 3] for i, n in enumerate(NAMES[:6])}
check(all(g.trusted_here(n, c) and not any(g.trusted_here(n, o) for o in CH if o != c) for n, c in want.items()), "T4 each name trusted on its own channel only")
# save twice so a backup exists, then damage the main copy: the restart falls back and keeps the decisions
g._save_join(); g._save_state(force=True); g._save_join()
g._save_state(force=True); g._save_join()
sp = g.cfg["state_file"]
cands = [x for x in (sp, sp + ".gz") if os.path.exists(x)]
for x in cands:
    with open(x, "r+b") as f:
        f.seek(0, 2); n = f.tell(); f.truncate(max(1, n // 2))
try:
    g2 = sg.SpamGuard(dict(g.file_cfg)); loaded = True
except Exception as e:
    loaded = False; print("load error", repr(e)[:100])
check(loaded, "T5 a half-written saved copy does not stop the program starting")
if loaded:
    kept = sum(1 for n, c in want.items() if g2.trusted_here(n, c))
    check(kept == len(want), f"T6 the last good copy brings every trust decision back ({kept} of {len(want)})")
    check(not any(n in g2.allow_senders for n in NAMES), "T7 nothing became trusted everywhere after the repair")

# ---- recovery: exact decisions back, never broader trust, repeatable, still channel-scoped ----
import glob, shutil, json as _json
def fresh_saved():
    m2 = mock(); h = guard(m2, floodguard=False); h.apply_settings({"mode": "protect"})
    h.cfg["channels"] = list(dict.fromkeys(list(h.cfg["channels"]) + CH))
    for i, n in enumerate(NAMES[:6]): h.give_verdict({"verdict": "not_spam", "sender": n, "text": "evening all", "path": ["07"], "packet": f"r{i}", "channel": CH[i % 3], "status": "genuine", "confirm": True})
    h.allow_senders.add("Q9 Global Pick")
    for _ in range(2): h._save_state(force=True); h._save_join()
    snap = ({n: sorted(d) for n, d in h.trust_on.items()}, sorted(h.allow_senders))
    return h, snap
def state_of(x): return ({n: sorted(d) for n, d in x.trust_on.items()}, sorted(x.allow_senders))
def files(h): sp = h.cfg["state_file"]; return sorted(glob.glob(sp + "*"))
def mains(h): return [f for f in files(h) if not f.endswith(".bak")]
def load(h):
    return sg.SpamGuard(dict(h.file_cfg))
for label, damage in (("empty", lambda f: open(f, "wb").close()),
                      ("truncated", lambda f: open(f, "r+b").truncate(max(1, os.path.getsize(f) // 3))),
                      ("not json", lambda f: open(f, "wb").write(b"{not json at all")),
                      ("missing last part", lambda f: open(f, "r+b").truncate(max(1, os.path.getsize(f) - 40)))):
    h, snap = fresh_saved()
    for f in mains(h): damage(f)
    try: g2 = load(h); okl = True
    except Exception as e: okl = False; print("load error", repr(e)[:80])
    check(okl, f"T8 {label}: starts")
    if okl:
        got = state_of(g2)
        check(got == snap, f"T8 {label}: exactly the earlier decisions come back")
        check(all(not g2.trusted_here(n, o) for i, n in enumerate(NAMES[:6]) for o in CH if o != CH[i % 3]), f"T8 {label}: still only on its own channel")
        # recover again: restart a second time, nothing was damaged by the first recovery
        g2._save_state(force=True); g2._save_join()
        try: g3 = load(h); check(state_of(g3) == snap, f"T9 {label}: a second restart still gives the same decisions")
        except Exception as e: check(False, f"T9 {label}: second restart failed {repr(e)[:60]}")
# no saved copy at all: safe start, nothing invented
h, snap = fresh_saved()
for f in files(h): os.remove(f)
g4 = load(h)
check(not g4.trust_on and not g4.allow_senders, "T10 no saved copy: starts with no trust, none invented")
print(f"testtrustlife683: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
