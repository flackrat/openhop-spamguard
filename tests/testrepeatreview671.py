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
check("Not spam, trust this name" in ui and "r.cant_learn" in ui, "a review row shows a one-tap trust button for such a name")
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
print(f"{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
