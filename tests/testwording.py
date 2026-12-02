# The reason lines on the Messages page read cleanly: no clause or sentence said twice, no line that only repeats its own
# tag, and never both "congested" and "busy" in one line. Checks every reason SpamGuard can give. Made-up values.
import re, time, logging
from harness import *
logging.disable(logging.CRITICAL)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
g=guard(mock()); now=time.time()
base={"ts":now,"sender":"Quarry Walker","text":"a made-up line about slate","channel":"Public","path":["C4"],"known":False}
cases={
 "floodguard":dict(openhop_policy_dropped=True,openhop_forwarded=False,openhop_dropped_by="floodguard"),
 "pubbot":dict(openhop_policy_dropped=True,openhop_forwarded=False,openhop_rule="pubbot:x"),
 "machine":dict(openhop_policy_dropped=True,openhop_forwarded=False,openhop_rule="machine:x"),
 "otherrule":dict(openhop_policy_dropped=True,openhop_forwarded=False,openhop_rule="other"),
 "rule":dict(openhop_policy_dropped=True,openhop_forwarded=False,openhop_dropped_by="rule"),
 "plain":dict(openhop_policy_dropped=True,openhop_forwarded=False),
 "letthrough_names":dict(random=True),
 "letthrough_copies":dict(campaign_senders=3),
 "letthrough_obf":dict(obfuscated=True),
 "genuine":dict(),
 "machine_text":dict(machine=True),
}
for src in list(g.Q_REASON)[:60]:
    cases["caught_"+str(src)]=dict(caught_by="blk",caught_source=src,caught_kind=src,sender="Quarry Walker")
lines=[]
for k,extra in cases.items():
    st,why=g._q_classify(dict(base,**extra)); lines.append((k,st,why))
check(len(lines)>=20,"enough cases: %d"%len(lines))
TAGS=("not passed on","stopped","held","let through","passed on","genuine")
for k,st,why in lines:
    low=why.lower()
    parts=[x.strip(" .,:;") for x in re.split(r"[.;:,]| but | and ",low) if len(x.strip())>8]
    check(len(parts)==len(set(parts)),"%s: a clause is said twice: %s"%(k,why))
    sents=[x.strip().lower() for x in re.split(r"(?<=[.!?])\s+",why) if x.strip()]
    check(len(sents)==len(set(sents)),"%s: a sentence is said twice: %s"%(k,why))
    check(not("congested" in low and "busy" in low),"%s: congested and busy together: %s"%(k,why))
    check(low.strip(" .") not in TAGS,"%s: only repeats its tag: %s"%(k,why))
    check(len(why)<=220,"%s: too long (%d)"%(k,len(why)))
ui=open("../ui.html").read()
check("NOT_PASSED" not in ui,"the page does not add a second 'Not passed on'")
check(not re.search(r"Not passed on[^<]{0,40}Not passed on",ui),"no doubled 'Not passed on' in the page text")
print(f"{ok} passed, {fail} failed"); import sys; sys.exit(1 if fail else 0)
