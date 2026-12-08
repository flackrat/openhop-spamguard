# 6.66.0: Auto level counts only fine marks on messages SpamGuard held or stopped. Marking ordinary chat that went
# out unheld as fine no longer freezes tightening; a fine mark on a held message still does, and still steps back
# once after a tightening. Through the same answer the page sends. Made-up names only.
import time, logging
from harness import *
logging.disable(logging.WARNING)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
def make(level=50, sug=70):
    m = mock(); g = guard(m, floodguard=False, level=level, level_auto=True)
    g.apply_settings({"mode": "protect"}); g.settings["level"] = level; g.settings["level_auto"] = True; g.rebuild_cfg()
    g.advisor = lambda: {"families": [{"key": "level", "ready": True}]}
    g.preview_summary = lambda: {"suggested": sug, "levels": [1], "early": False}
    return g
def answer(g, status, n=1, matched=None):
    for i in range(n):
        r = g.give_verdict({"verdict": "not_spam", "sender": f"Pat Lane {i}", "text": f"evening all {i} {status}",
                            "path": ["07"], "packet": f"{status}{i:04d}", "channel": "Public", "status": status,
                            "matched": matched, "trust": "none", "confirm": True})
        assert r.get("ok"), r
T0 = time.time()
g = make(50, 70); answer(g, "genuine", 5)
g._maybe_auto_level(time.time())
check(g.cfg["level"] == 60, "fine marks on unheld chat no longer stop tightening: %s, %s" % (g.cfg["level"], g._auto_level.get("waiting")))
check("fine" not in str(g._auto_level.get("waiting") or ""), "and it doesn't say it is holding still for them")
g = make(50, 70); answer(g, "letthrough", 2)
g._maybe_auto_level(time.time()); check(g.cfg["level"] == 60, "nor do fine marks on messages that went out though they looked like spam")
g = make(50, 70); answer(g, "held", 1, matched="blk1")
g._maybe_auto_level(time.time())
check(g.cfg["level"] == 50 and "fine" in str(g._auto_level.get("waiting") or ""), "a fine mark on a held message still holds the level still")
g = make(50, 70); answer(g, "stopped", 1, matched="blk1")
g._maybe_auto_level(time.time()); check(g.cfg["level"] == 50, "and on a stopped message")
g = make(50, 80); g._maybe_auto_level(T0); check(g.cfg["level"] == 60, "tightened")
answer(g, "genuine", 3); g._maybe_auto_level(T0 + 800)
check(g.cfg["level"] == 60, "unheld fine marks after a tightening don't step it back: %s" % g.cfg["level"])
answer(g, "held", 1, matched="blk1"); g._maybe_auto_level(T0 + 1700)
check(g.cfg["level"] == 55, "a held one does, once: %s" % g.cfg["level"])
print(f"{ok} passed, {fail} failed")
import sys; sys.exit(1 if fail else 0)
