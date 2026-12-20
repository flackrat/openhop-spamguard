# 6.82.0: trust given to a look-alike name stays on its channel, undo lifts it, and a restart keeps exactly that state.
# Made-up names.
import logging
from harness import *
logging.disable(logging.WARNING)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
m = mock(); g = guard(m, floodguard=False); g.apply_settings({"mode": "protect"})
g.cfg["channels"] = list(dict.fromkeys(list(g.cfg["channels"]) + ["Public", "Second"]))
NAME = "\u0405tu\u0415Q9"
def mark(pk, ch, v="not_spam"):
    return g.give_verdict({"verdict": v, "sender": NAME, "text": "evening all", "path": ["07"], "packet": pk, "channel": ch, "status": "genuine", "confirm": True})
mark("a1", "Public")
check(NAME in g.allow_senders and g.is_known(NAME), "a look-alike name is trusted everywhere after one answer")
check(len([e for e in g.trust_events if e.get("sender") == NAME and not e.get("revoked")]) == 1, "one trust record")
g._save_join(); g._save_state(force=True); g._save_join()
g2 = sg.SpamGuard(dict(g.file_cfg))
check(NAME in g2.allow_senders, "a restart keeps the trust")
mark("b1", "Second")
check(len([e for e in g.trust_events if e.get("sender") == NAME and not e.get("revoked")]) == 1, "marking on a second channel does not add a second record")
g.give_verdict({"verdict": "none", "sender": NAME, "text": "evening all", "path": ["07"], "packet": "b1", "channel": "Second", "status": "genuine", "confirm": True})
check(NAME in g.allow_senders, "taking back a later answer keeps the trust the first one gave")
g.give_verdict({"verdict": "none", "sender": NAME, "text": "evening all", "path": ["07"], "packet": "a1", "channel": "Public", "status": "genuine", "confirm": True})
check(NAME not in g.allow_senders, "undo lifts the trust it gave")
for i in range(5):
    mark("c%d" % i, "Public")
check(NAME in g.allow_senders and len([e for e in g.trust_events if e.get("sender") == NAME and not e.get("revoked")]) == 1, "repeated marks do not pile up entries")
g._save_join(); g._save_state(force=True); g._save_join()
g3 = sg.SpamGuard(dict(g.file_cfg))
check(NAME in g3.allow_senders, "after undo and restart the state is as left")
# the server checks the channel itself: a made-up channel name never turns into trust anywhere
try:
    g.give_verdict({"verdict": "not_spam", "sender": "Q1Plain Name", "text": "hi", "path": ["07"], "packet": "z1", "channel": "No such channel", "status": "trust", "trust": "channel", "confirm": True})
    refused = False
except ValueError:
    refused = True
check(refused and "Q1Plain Name" not in g.allow_senders and "Q1Plain Name" not in g.trust_on, "an unknown channel is refused, not widened to everywhere")
r = g.give_verdict({"verdict": "not_spam", "sender": NAME + "x", "text": "hi", "path": ["07"], "packet": "z2", "channel": "No such channel", "status": "genuine", "confirm": True})
check(r.get("ok") and NAME + "x" not in g.allow_senders, "a mark from an unknown channel still works and trusts nothing everywhere")
print(f"testtrustpersist682: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
