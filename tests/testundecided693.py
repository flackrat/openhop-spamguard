# 6.93.0: "Leave undecided" and "Clear review queue". They take the question away and change nothing else: no answer,
# trust, block, setting or learning, and the messages stay listed. All names and messages are made up.
import copy, json, logging, sys, time
from harness import *
logging.disable(logging.WARNING)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
T=time.time()
HOP=dict(caught_by="b2",caught_kind="hop",caught_source="burst")
def row(sender,text,ago=60,**k):
    d={"ts":T-ago,"packet":k.pop("packet",sender+"/"+str(ago)),"sender":sender,"text":text,"path":["C4","9D"],"channel":"Public","random":False,"obfuscated":False,
       "known":False,"campaign_senders":0,"caught_by":None,"caught_kind":None,"caught_source":None,"own":False,"machine":None}
    d.update(k); return d
RAW=[row("Quarry Gil","Morning from the ridge, all clear",90,**HOP), row("Quarry Hal","Morning from the ridge, all clear",80,**HOP),
     row("Quarry Ida","Anyone selling a mast near the quarry?",70,**HOP), row("Quarry Jon","Testing from the old mill tonight",60,**HOP),
     row("Quarry Kay","Lovely sunset over the lake",50,known=True)]
def fresh(raw=None,**over):
    g=guard(mock(),**over); rows=list(RAW if raw is None else raw); g._q_rows=lambda d:(rows,"memory"); return g,rows
def ask(g,v,r=None,**k):
    b={"verdict":v}
    if r: b.update({x:r[x] for x in ("sender","text","packet","channel","path")},status="held",matched=r["caught_by"])
    b.update(k); return g.give_verdict(b)
def lists(g,status="review",**k): return g.quarantine(dict({"status":status,"days":7},**k))
OWN={"undecided","review_again","saved","saved_at","ts","last_save","time"}
def fingerprint(g):   # everything that is saved, except the two new records and the clock
    d=json.loads(json.dumps(g.state_dict(),default=str)); return {k:v for k,v in d.items() if k not in OWN}
def differs(a,b): return sorted(k for k in set(a)|set(b) if a.get(k)!=b.get(k))
SIDE=("labels","label_at","blocks","allow_senders","allow_hops","allow_texts","reviewed_names","trust_on","trust_events","mark_counts","spam_texts","verdict_done",
      "suppressed","settings","evidence_notes","sentences","day_seen","known")
def sides(g): return {k:copy.deepcopy(getattr(g,k)) for k in SIDE if hasattr(g,k)}

# one message and its copies
g,rows=fresh(); g.quarantine({"status":"review"}); _salt=g.undo_salt
check(lists(g)["counts"]["review"]==4,"four held messages wait for an answer")
s0,f0,c0=sides(g),fingerprint(g),dict(g.cfg)
idle=differs(f0,fingerprint(g))   # what moves by itself between two looks
r=ask(g,"undecided",rows[0])
check(r["ok"] and "undecided" in r["message"].lower(),f"it says what it did ({r})")
q=lists(g)
check(q["counts"]["review"]==2 and {x["sender"] for x in q["rows"]}=={"Quarry Ida","Quarry Jon"},f"the message and its copy under another name are no longer asked about ({q['counts']})")
check(q["counts"]["undecided"]==2 and q["counts"]["reviewed"]==0 and q["counts"]["matched"]==0,"they count as undecided, not as answered")
check(sides(g)==s0,f"no answer, trust, block, setting or learning changed ({[k for k in s0 if sides(g)[k]!=s0[k]]})")
check(set(differs(f0,fingerprint(g)))<=set(idle),f"nor did anything else that is saved ({differs(f0,fingerprint(g))})")
check(dict(g.cfg)==c0,"nor any setting in use")
for st in ("all","held","undecided"):
    got=[x for x in lists(g,st)["rows"] if x["text"].startswith("Morning")]
    check(len(got)==1 and got[0]["copies"]==2 and got[0]["undecided"] and not got[0]["asks"] and got[0]["label"] is None,f"still listed under {st}, marked undecided, with both copies")
check(len(lists(g,"undecided",group=False)["rows"])==2,"each copy is still its own record")
check(g.to_review()==2,"the count on Overview follows")
check(g.workload_metrics({"days":7})["left_undecided"]==1 and g.workload_metrics({"days":7})["spam_marks"]==0 and g.workload_metrics({"days":7})["not_spam_marks"]==0,"reported apart from your answers")
check("Morning" not in json.dumps(g.state_dict()["undecided"]) and "Quarry" not in json.dumps(g.state_dict()["undecided"]),"no message text or name is kept in the record")
rows.append(row("Quarry Lou","Morning from the ridge, all clear",5,**HOP)); g._q_cache={}
check(lists(g)["counts"]["review"]==2,"a later copy is not asked about either")
rows.append(row("Quarry Lou","Morning from the ridge, all clear",4,channel="#trailchat",**HOP)); g._q_cache={}
check(lists(g)["counts"]["review"]==3,"the same words on another channel are a separate question")
del rows[-2:]; g._q_cache={}

# asked again, and answered later
ask(g,"reopen",rows[0]); check(lists(g)["counts"]["review"]==4 and not g.undecided,"Ask me again puts it back")
ask(g,"undecided",rows[0]); ask(g,"not_spam",rows[0],trust="none",confirm=True); g._q_cache={}
q=lists(g,"all"); c=lists(g)["counts"]
check(c["reviewed"]==1 and c["undecided"]==0,f"an answer replaces undecided ({c})")
try: ask(g,"undecided",rows[0]); check(False,"an answered message can't be left undecided over the answer")
except ValueError: check(g.labels!={}, "an answered message can't be left undecided over the answer")
g,rows=fresh(); ask(g,"undecided",rows[2]); ask(g,"spam",rows[2],confirm=True); g._q_cache={}
check(lists(g)["counts"]["reviewed"]==1 and not g.undecided and "spam" in g.labels.values(),"or a Spam answer, with all it normally does")

# clear review queue
g,rows=fresh(); _salt=g.undo_salt; s0=sides(g); asof=lists(g)["as_of"]
r=ask(g,"undecided_all",until=asof)
check(not r["ok"] and "4 messages" in r["confirm"] and "stay in Messages" in r["confirm"] and not g.undecided,f"it asks first and says the messages stay ({r})")
rows.append(row("Quarry Max","Just arrived while you were reading",-2,**HOP)); g._q_cache={}
r=ask(g,"undecided_all",until=asof,confirm=True); g._q_cache={}
q=lists(g)
check(r["ok"] and [x["sender"] for x in q["rows"]]==["Quarry Max"],f"all that was listed is cleared, and one that came in since still waits ({[x['sender'] for x in q['rows']]})")
check(q["counts"]["undecided"]==4 and sides(g)==s0,"with nothing else changed")
check(len(lists(g,"all",group=False)["rows"])==6,"every message is still there")
ask(g,"reopen_all"); check(lists(g)["counts"]["review"]==5 and not g.undecided,"Ask me again about all puts them back")
g,rows=fresh([row(f"Quarry N{i}",f"Different words number {i} about the {chr(97+i%26)*4} {i*7919}",60+i,**HOP) for i in range(620)])
ask(g,"undecided_all",confirm=True); g._q_cache={}
check(lists(g)["counts"]["review"]==0 and lists(g)["counts"]["undecided"]==620,f"a queue longer than a page is cleared whole ({lists(g)['counts']})")
check(ask(g,"undecided_all")["ok"],"nothing waiting: it says so and asks nothing")
for bad in ({"verdict":"undecided"},{"verdict":"undecided","text":""},{"verdict":"dunno"}):
    try: g.give_verdict(bad); check(False,f"refused: {bad}")
    except ValueError: check(True,"")
check(ask(g,"undecided_all",until="soon")["ok"],"a bad time is treated as now")

# asked again after it had stopped waiting by itself
old=row("Quarry Ned","An old one from two days ago",2*86400,**HOP)
g,rows=fresh([old]); g.cfg["review_settle"]=True
if lists(g)["counts"]["review"]==0:
    ask(g,"undecided",old); ask(g,"reopen",old); g._q_cache={}
    check(lists(g)["counts"]["review"]==1,"Ask me again asks again, however old the message is")
else: check(False,"an old question stops waiting by itself")

# kept over a restart, limited, and gone with a reset
g,rows=fresh(); ask(g,"undecided",rows[0]); save_now(g)
g2=sg.SpamGuard(dict(g.file_cfg)); g2._q_rows=lambda d:(rows,"memory")
check(dict(g2.undecided).keys()==dict(g.undecided).keys() and lists(g2)["counts"]["undecided"]==2,f"kept over a restart ({len(g2.undecided)})")
for i in range(g.UNDECIDED_KEEP+50): g.undecided[f"q{i}"]=T
g.undecided["qold"]=T-40*86400; g._review_trim()
check(len(g.undecided)==g.UNDECIDED_KEEP and "qold" not in g.undecided,"the record is limited in size and age")
g2.reset_all(); check(not g2.undecided and not g2.review_again,"a full reset clears it")
print(f"testundecided693: {ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
