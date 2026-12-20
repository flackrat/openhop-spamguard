# Marking a message fine from a name written with look-alike letters trusts that exact spelling (6.81.0), so it
# does not have to be marked again; a similar-looking spelling is not trusted; Undo takes it back. Made-up names.
import logging
from harness import *
logging.disable(logging.WARNING)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
m = mock(); g = guard(m, floodguard=False); g.apply_settings({"mode": "protect"})
NAME = "\u0405tu\u0415Q7"   # Latin letters mixed with Cyrillic look-alikes
CLEAN = "StuEQ7"
check(sg.is_obfuscated(NAME, name=True) and not sg.is_obfuscated(CLEAN, name=True), "the test name reads as look-alike letters")
def fine(sender, pk, trust=None):
    b = {"verdict": "not_spam", "sender": sender, "text": "evening all", "path": ["07"], "packet": pk, "channel": "Public", "status": "genuine", "confirm": True}
    if trust: b["trust"] = trust
    return g.give_verdict(b)
r = fine(NAME, "p1")
check(r.get("ok") and g.trusted_here(NAME, "Public"), "one fine mark trusts that spelling: %s" % r.get("message"))
check("offer_trust" not in r, "no separate offer is needed")
check("\u0405tu\u0415Q8" not in g.trust_on and CLEAN not in g.trust_on, "other spellings are not trusted")
check(g.trusted_here(NAME, "Public"), "the name now passes as known")
r2 = fine("Pat Lane", "p2"); check("Pat Lane" not in g.allow_senders, "an ordinary name is not trusted by a mark alone")
m2 = mock(); g2 = guard(m2, floodguard=False); g2.apply_settings({"mode": "protect"})
r3 = g2.give_verdict({"verdict": "not_spam", "sender": NAME, "text": "evening all", "path": ["07"], "packet": "q1", "channel": "Public", "status": "genuine", "trust": "none", "confirm": True})
check(not g2.trusted_here(NAME, "Public"), "choosing not to trust is respected")
r4 = g.give_verdict({"verdict": "none", "sender": NAME, "text": "evening all", "path": ["07"], "packet": "p1", "channel": "Public", "status": "genuine", "confirm": True})
check(not g.trusted_here(NAME, "Public"), "taking the answer back lifts the trust: %s" % r4.get("message"))
print(f"testlookalikemark681: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
