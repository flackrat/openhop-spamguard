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
check(g.trusted_here(NAME, "Public"), "trusted on the channel it was marked on")
check(not g.trusted_here(NAME, "Second") and NAME not in g.allow_senders, "not trusted on another channel, nor everywhere")
g._save_join(); g._save_state(force=True); g._save_join()
g2 = sg.SpamGuard(dict(g.file_cfg))
check(g2.trusted_here(NAME, "Public") and not g2.trusted_here(NAME, "Second"), "a restart keeps the trust on that channel only")
mark("b1", "Second")
check(g.trusted_here(NAME, "Second") and g.trusted_here(NAME, "Public"), "marking on a second channel trusts there too")
g.give_verdict({"verdict": "none", "sender": NAME, "text": "evening all", "path": ["07"], "packet": "b1", "channel": "Second", "status": "genuine", "confirm": True})
check(not g.trusted_here(NAME, "Second"), "undo lifts the trust it gave")
for i in range(5):
    mark("c%d" % i, "Public")
check(g.trusted_here(NAME, "Public") and len(g.trust_on.get(NAME, {})) <= 2, "repeated marks do not pile up entries")
g._save_join(); g._save_state(force=True); g._save_join()
g3 = sg.SpamGuard(dict(g.file_cfg))
check(g3.trusted_here(NAME, "Public") and not g3.trusted_here(NAME, "Second"), "after undo and restart the state is as left")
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
