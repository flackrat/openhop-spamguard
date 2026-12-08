# Red-team item 12 permanent regression (8 Dec 2026): SpamGuard and FloodGuard on one simulated clock, judged by
# openHop's real policy engine. They act independently: content spam is SpamGuard's, airtime is FloodGuard's, and
# neither turns the other's action into a judgement about a source. Made-up names, codes and texts only.
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
import redteam_floodguard as rf
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
rf.item12()
S = rf.RES["item12"]
a, b, c, d, e = (S[k] for k in sorted(S))
check(a["fg_limit"] is None and a["text_verdicts"]["Z12345|4"] == "drop", "a: content spam with low airtime: SpamGuard holds it, FloodGuard sets no limit")
check(a["text_verdicts"]["Amy B|3"] == "allow", "a: an ordinary nearby message passes")
check(b["fg_limit"] and not b["spamguard_holds"], "b: legitimate high airtime: FloodGuard limits far floods, SpamGuard holds nothing")
check(b["text_verdicts"]["Amy B|3"] == "allow", "b: a nearby message passes under the flood limit")
check(c["fg_limit"] and c["text_verdicts"]["Z12345|4"] == "drop" and c["text_verdicts"]["Amy B|3"] == "allow", "c: both act; spam from nearby is still SpamGuard's; an ordinary message passes")
check(all(not n.startswith("spamguard:flood") for n in c["sg_rules"]), "c: SpamGuard's content rules and FloodGuard's rules stay separate")
check(d["text_verdicts"]["Pat A|2"] == "allow" and not {k for k in d["spamguard_holds"] if k in ("text", "words", "imposter", "hop")}, "d: many genuine short messages on their usual routes: no content, copy or route hold")
print("observation d: SpamGuard holds", d["spamguard_holds"], "FloodGuard limit", d["fg_limit"])
check(e["text_verdicts"]["Odd One|5"] == "allow" and not e["spamguard_holds"], "e: duplicates of one unusual message: no SpamGuard hold from the copies")
print(f"{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
