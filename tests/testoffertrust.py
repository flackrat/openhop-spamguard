# 6.66.0: marking a message fine from a name that can't become known by talking (it reads as mashed or made up)
# says so and offers trust; accepting trusts the name where it was seen, and taking the answer back lifts it.
# Ordinary names and names already trusted get no offer. Made-up names only.
import logging
from harness import *
logging.disable(logging.WARNING)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
m = mock(); g = guard(m, floodguard=False); g.apply_settings({"mode": "protect"})
def fine(sender, status="held", trust="none", pk="p1"):
    return g.give_verdict({"verdict": "not_spam", "sender": sender, "text": "evening all", "path": ["07"], "packet": pk,
                           "channel": "Public", "status": status, "matched": "blk1" if status == "held" else None,
                           "trust": trust, "confirm": True})
r = fine("ZQ!X7,KP")
check(r.get("ok") and r.get("offer_trust", {}).get("sender") == "ZQ!X7,KP", "a mashed name gets the offer: %s" % r)
check("Public" in r["offer_trust"]["question"] and r["offer_trust"]["channel"] == "Public", "on the channel it was seen on")
r = fine("Q7KD9XWZ", status="genuine", pk="p2")
check("offer_trust" in r, "a made-up-looking name too, even when the message wasn't held")
check("offer_trust" not in fine("Pat Lane", pk="p3"), "an ordinary name gets no offer")
check("offer_trust" in fine("QZ,Q9XYZ", pk="p4"), "a callsign-style name gets the offer while callsign names are off (the default)")
g.apply_settings({"callsign_names": True})
check("offer_trust" not in fine("QZ,Q9XYZ", pk="p4b"), "with them on it can become known, so no offer")
g.apply_settings({"callsign_names": False})
# accepting it: the page sends the trust as its own answer
r = g.give_verdict({"verdict": "not_spam", "sender": "ZQ!X7,KP", "text": "evening all", "path": ["07"], "packet": "p1",
                    "channel": "Public", "status": "trust", "trust": "channel", "confirm": True})
check(r.get("ok") and g.trusted_here("ZQ!X7,KP", "Public"), "accepting trusts the name on that channel: %s" % r.get("message"))
check("offer_trust" not in r, "and doesn't ask again")
check("offer_trust" not in fine("ZQ!X7,KP", pk="p5"), "once trusted, no more offers")
g.give_verdict({"verdict": "none", "sender": "ZQ!X7,KP", "text": "evening all", "path": ["07"], "packet": "p1", "channel": "Public", "status": "trust"})
check(not g.trusted_here("ZQ!X7,KP", "Public"), "taking the answer back lifts the trust")
ui = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ui.html")).read()
check("d.offer_trust" in ui and 'status:"trust"' in ui, "the page asks, and sends the trust as its own answer")
print(f"{ok} passed, {fail} failed")
import sys; sys.exit(1 if fail else 0)
