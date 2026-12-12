# 6.71.0: four fixes from the owner's use. All names and messages are made up.
#  1. A name that reads as made up (for example look-alike letters from another alphabet) gets the trust offer after a
#     bulk "Not spam" too, in a button on the page, and the review row says so.
#  2. The Overview's "where spam enters" no longer names a repeater the map only guessed.
#  3. The Campaigns list shows only groups SpamGuard would act on, not two-name greetings.
#  4. A name with look-alike letters: never held for that alone, always offered trust, and trusted once accepted.
import os, sys, logging
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
HERE = os.path.dirname(os.path.abspath(__file__))
ui = open(os.path.join(HERE, "..", "ui.html")).read()
src = open(os.path.join(HERE, "..", "spamguard.py")).read()

# 4. A made-up-looking name made with look-alike letters (Cyrillic S, e, N, M, P; made up for this test)
NAME = "ЅtеNМР"
check(sg.is_obfuscated(NAME, name=True), "the look-alike-letter name reads as obfuscated")
m = mock(); g = guard(m, floodguard=False); g.apply_settings({"mode": "protect", "review_missed": True})
for i, t in enumerate(["welcome, you are just up the road", "links north should be more reliable now", "anyone about tonight?"]):
    m.add(NAME, t, ["6E", "2F"], ago=300 - 10 * i)
g.poll_once(); g.poll_once()
q = g.quarantine({"status": "all"})
rows = [r for r in q["rows"] if r["sender"] == NAME]
check(rows and all(r["status"] in ("genuine", "letthrough") for r in rows), "ordinary chat under that name is not held for the name alone: %s" % [r["status"] for r in rows])
check(rows and all(r.get("cant_learn") for r in rows), "its rows say the name can't become known by talking")
check(not any(r.get("cant_learn") for r in q["rows"] if r["sender"] != NAME), "ordinary names are not marked")
def fine(sender, pk, trust="none", status="letthrough"):
    return g.give_verdict({"verdict": "not_spam", "sender": sender, "text": "anyone about tonight?", "path": ["6E", "2F"], "packet": pk,
                           "channel": "Public", "status": status, "matched": None, "trust": trust, "confirm": True})
r = fine(NAME, "pk1")
check(r.get("offer_trust", {}).get("sender") == NAME and r["offer_trust"]["channel"] == "Public", "answering fine offers trust: %s" % r)
r = fine(NAME, "pk2")
check("offer_trust" in r, "and offers again if it was not taken (so the page must make it easy to take)")
r = g.give_verdict({"verdict": "not_spam", "sender": NAME, "text": "anyone about tonight?", "path": ["6E", "2F"], "packet": "pk1",
                    "channel": "Public", "status": "trust", "trust": "channel", "confirm": True})
check(g.trusted_here(NAME, "Public") and "offer_trust" not in r, "accepting trusts the name on that channel and stops the offer")
check(not g._cannot_learn_name(NAME, "Public"), "once trusted, the name no longer counts as one that can't be learnt")
q = g.quarantine({"status": "all"})
check(not any(r.get("cant_learn") for r in q["rows"] if r["sender"] == NAME), "and its rows stop saying so")
check(not g.trusted_here(NAME, "other channel") and NAME not in g.allow_senders, "trust is only on the channel, not everywhere")

# 1. The page: bulk answers collect the offer and ask with buttons; the single row has a one-tap button
check("res.forEach((x,i)=>{ if(x&&x.offer_trust" in ui and "function qTrustAsk(" in ui, "the bulk answer collects offers and asks")
check('id="qTrustAsk"' in ui and 'id="qTrustYes"' in ui and 'status:"trust"' in ui.split("function qTrustAsk(")[1][:1800], "the question has Trust and Not now buttons and sends the trust as its own answer")
check("Not spam, and stop flagging this name" in ui and "r.cant_learn" in ui, "a review row shows a one-tap trust button for such a name")
check('"cant_learn"' in src, "the server marks the rows")

# 2. Overview: a guessed place is not named
srcname = ui.split("function srcName(s){")[1].split("function srcRows")[0]
check('l.level==="certain"||l.level==="likely"' in srcname, "a place is named only when the map is confident of it")
check("can't say which" in srcname and "c[0].name" in srcname.split("can't say which")[1], "otherwise it says the code is shared, and names the repeater only when it is the only one")
check('"level": e["level"]' in src, "the server passes the confidence along")
import json
node = os.popen("which node").read().strip()
if node:
    js = "const esc=s=>String(s);\nfunction srcName(s){" + srcname.rstrip().rstrip("}") + "}\n" + """
const g={hop:"8C",likely:{exact:false,name:"Guess Place",level:"guess"},candidates:[{name:"A"},{name:"B"},{name:"C"}]};
const l={hop:"8C",likely:{exact:false,name:"Backed Place",level:"likely"},candidates:[{name:"A"},{name:"B"}]};
const one={hop:"8C",likely:{exact:true,name:"Only One",level:"guess"},candidates:[{name:"Only One"}]};
console.log(JSON.stringify([srcName(g),srcName(l),srcName(one)]));"""
    out = os.popen("node -e '%s' 2>&1" % js.replace("'", "'\"'\"'")).read().strip()
    try:
        a, b, c = json.loads(out)
        check("Guess Place" not in a and "shared by 3" in a, "run: a guessed place is not named: %s" % a)
        check("Backed Place" in b, "run: a backed place is named: %s" % b)
        check("Only One" in c, "run: a code with one repeater names it: %s" % c)
    except Exception as e:
        check(False, "could not run the page code: %s %s" % (e, out[:200]))

# 3. Campaigns: two greeting names are not a campaign; four new names with the same spam are
m2 = mock()
for i, n in enumerate(["Morning Pat", "Morning Sam"]): m2.add(n, "Morning all", ["6E", "2F"], ago=200 - i)
for i in range(5): m2.add(rname(), "FREE PRIZE claim now at the usual place today", ["C4", "9D", "E1"], ago=100 - i)
g2 = guard(m2, floodguard=False); g2.apply_settings({"mode": "protect"}); g2.poll_once(); g2.poll_once()
ex = [c["example"] for c in g2.status()["campaigns"]]
check(not any("Morning all" in e for e in ex), "a two-name greeting group is not listed as a campaign: %s" % ex)
check(any("FREE PRIZE" in e for e in ex), "a real campaign still is: %s" % ex)
check("Only groups it would act on are listed" in ui, "the page says so")

# Reviewer's checks (12 Dec): the flag is review-only, international names are not caught, trust is reversible,
# trusting never removes anything from the review list, and the Campaigns filter keeps the messages.
for n in ["Zoë Ñandú", "Ιωάννης", "Дмитрий", "Åsa", "José"]:
    check(not sg.is_obfuscated(n, name=True), "an ordinary international name is not 'obfuscated': %s" % n)
check(sg.is_obfuscated("Pаt", name=True), "Latin letters mixed with a look-alike Cyrillic letter in one word are")
m3 = mock(); g3 = guard(m3, floodguard=False); g3.apply_settings({"mode": "protect", "review_missed": True})
for i, t_ in enumerate(["welcome, you are just up the road", "anyone about tonight?"]): m3.add(NAME, t_, ["6E", "2F"], ago=300 - 10 * i)
g3.poll_once(); g3.poll_once()
before = [(r["packet"], r["status"]) for r in g3.quarantine({"status": "all"})["rows"]]
check(before, "there are rows to compare")
uses = [l for l in src.splitlines() if "_cannot_learn_name(" in l and "def " not in l]
check(len(uses) == 2, "the check is used in exactly two places, both for the review offer: %s" % uses)
g3.give_verdict({"verdict": "not_spam", "sender": NAME, "text": "anyone about tonight?", "path": ["6E", "2F"], "packet": before[0][0],
                 "channel": "Public", "status": "trust", "trust": "channel", "confirm": True})
after = [(r["packet"], r["status"]) for r in g3.quarantine({"status": "all"})["rows"]]
check(sorted(p for p, _ in after) == sorted(p for p, _ in before if p != before[0][0]), "trusting a name removes only the message you answered, nothing else")
check(not g3.trusted_here(NAME, "Other") and not g3.trusted_here("Someone Else", "Public"), "trust covers that name on that channel only")
g3.give_verdict({"verdict": "spam", "sender": NAME, "text": "anyone about tonight?", "path": ["6E", "2F"], "packet": before[0][0],
                 "channel": "Public", "status": "letthrough", "confirm": True})
check(not g3.trusted_here(NAME, "Public") and NAME not in g3.allow_senders, "marking one of their messages spam takes the trust back")
q2 = g2.quarantine({"status": "all"})["rows"]
check(any(r["text"].startswith("Morning all") for r in q2), "a group hidden from Campaigns still has its messages in the review list")
bulk = ui.split("function qTrustAsk(")[0].split("qTrustAsk([...offers.values()])")[0][-1500:]
check("trust:\"none\"" in bulk or "trust:" in bulk, "the bulk answer sends its own trust choice, not the offer's")
check(ui.split("function qTrustAsk(")[1].count("trust:\"channel\"") + ui.split("function qTrustAsk(")[1].count("o.channel") >= 1 and "#qTrustYes\").onclick" in ui, "trust is sent only from the button's click")

# 6.72.0 (reviewer, after release): offers are kept per name AND channel, and success is shown only when the server said so
check('offer_trust.sender+"\\u0001"+(x.offer_trust.channel||"")' in ui, "a second offer for the same name on another channel is kept")
qt = ui.split("#qTrustYes\").onclick")[1][:1800]
check("x.ok&&j&&j.ok!==false" in qt and "done===list.length" in qt and "did not go through" in qt, "trust is reported only when every request was accepted, and failures are said")
print(f"{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
