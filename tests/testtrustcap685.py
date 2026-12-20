# 6.85.0: at capacity, with repeated grants, ends, restarts and pruning, every live trust still has a live record explaining it.
import logging, time as _t
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
g = guard(mock(), floodguard=False); g.apply_settings({"mode": "protect"})
live = [f"Qlive Q{i}" for i in range(5)]
for n in live: g._grant_trust(n, "Public", "marked", "p-" + n)
def explained(x):
    bad = []
    for n, chs in x.trust_on.items():
        for ch in chs:
            if not any(e["sender"] == n and e.get("channel") == ch and not e.get("revoked") for e in x.trust_events): bad.append((n, ch))
    return bad
for rnd in range(3):
    for i in range(1500):
        n = f"Qchurn Q{rnd}x{i}"
        g._grant_trust(n, "Public", "marked", f"c{rnd}-{i}"); g._revoke_trust(n, "spam"); g.trust_on.pop(n, None)
    check(len(g.trust_events) <= 4000, f"R{rnd}: record list stays within its limit ({len(g.trust_events)})")
    check(not explained(g), f"R{rnd}: every live trust has a live record")
    check(all(g.trusted_here(n, "Public") for n in live), f"R{rnd}: live trust still works")
    g._save_join(); g._save_state(force=True); g._save_join()
    g = sg.SpamGuard(dict(g.file_cfg))
    check(not explained(g), f"R{rnd}: still explained after a restart")
    check(all(g.trusted_here(n, "Public") for n in live), f"R{rnd}: live trust survives the restart")
print(f"{ok} passed, {fail} failed")
