# 6.67.0: two guards. (1) A message under a copied name that got through only by a route shorter than the held
# copies' (copy_far_only) cannot earn its name the known pass. (2) A "not spam" answer sent straight to the action
# endpoint for a message that was never held or stopped does not stop Auto level tightening. Made-up names only.
import time, logging
from harness import *
logging.disable(logging.WARNING)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
# 1. copy floor and known status
m = mock(); g = guard(m, floodguard=False, known_min_msgs=2, known_min_minutes=0, copy_far_only=True)
g.apply_settings({"mode": "protect"}); g.cfg["copy_far_only"] = True
g.blocks["imposter:t1"] = {"kind": "imposter", "value": "F1", "who": "Pat Lane", "min_hops": 6, "reason": "t", "source": "manual", "channel": "Public"}
class E:
    def __init__(s, path): s.sender = "Pat Lane"; s.path = path; s.ts = time.time(); s.matched = None; s.random = s.obfuscated = False; s.text = "evening all"; s.channel = "Public"
    first_hop = property(lambda s: s.path[0] if s.path else "")
near, far = E(["F1", "5B", "07"]), E(["F1", "A1", "B2", "C3", "D4", "E5", "07"])
check(g._under_copy_floor(near) and not g._under_copy_floor(far), "the floor sees the short copy, not the far one")
g._said_before = lambda e: False
g.learn_sender(near, False); g.learn_sender(near, False); g.learn_sender(near, False)
check(not g.is_known("Pat Lane") and "Pat Lane" not in g.known, "short-route copies never earn the known pass: %s" % g.known.get("Pat Lane"))
g.learn_sender(far, False); far.ts += 5; g.learn_sender(far, False)
check(g.is_known("Pat Lane"), "an ordinary arrival still counts")
g.cfg["copy_far_only"] = False
g2 = guard(mock(), floodguard=False, known_min_msgs=1, known_min_minutes=0); g2._said_before = lambda e: False
g2.learn_sender(near, False); check(g2.is_known("Pat Lane"), "with the setting off nothing changes")
# 2. a direct not_spam on an unheld message
def make():
    m = mock(); g = guard(m, floodguard=False, level=50, level_auto=True); g.apply_settings({"mode": "protect"})
    g.settings["level"] = 50; g.settings["level_auto"] = True; g.rebuild_cfg()
    g.advisor = lambda: {"families": [{"key": "level", "ready": True}]}
    g.preview_summary = lambda: {"suggested": 70, "levels": [1], "early": False}; return g
g = make(); g.action("not_spam", {"sender": "Pat Lane", "text": "evening all", "path": ["07"], "packet": "d1", "channel": "Public", "trust": "none"})
g._maybe_auto_level(time.time()); check(g.cfg["level"] == 60 and not g.genuine_marks, "a direct answer on an unheld message does not freeze Auto level: %s" % g.cfg["level"])
g = make(); g.action("not_spam", {"sender": "Pat Lane", "text": "evening all", "path": ["07"], "packet": "d2", "channel": "Public", "trust": "none", "matched": "blk1"})
g._maybe_auto_level(time.time()); check(g.cfg["level"] == 50 and len(g.genuine_marks) == 1, "one on a held message still does: %s" % g.cfg["level"])
g = make(); g.give_verdict({"verdict": "not_spam", "sender": "Pat Lane", "text": "hello there", "path": ["07"], "packet": "d3", "channel": "Public",
                            "status": "held", "matched": None, "trust": "none", "confirm": True})
check(len(g.genuine_marks) == 1, "and one through the page's own answer on a held message counts even with no rule named")
print(f"{ok} passed, {fail} failed")
import sys; sys.exit(1 if fail else 0)
