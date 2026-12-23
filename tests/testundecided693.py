# 6.93.0: "Leave undecided" and "Clear review queue". They take the question away and change nothing else: no answer,
# trust, block, setting or learning, and the messages stay listed. All names and messages are made up.
import copy, json, logging, os, sys, time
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

# --- the questions a review raised ---
# the cutoff is the newest message the list was made from: one that arrived before the list but was read after it still waits
g,rows=fresh(); q=lists(g); check(q["as_of"]==max(r["ts"] for r in rows),f"the list says how far it goes by its messages, not the clock ({T-q['as_of']:.0f} s)")
rows.append(row("Quarry Max","Heard already but not read yet",20,**HOP)); g._q_cache={}
ask(g,"undecided_all",until=q["as_of"],confirm=True); g._q_cache={}
check([x["sender"] for x in lists(g)["rows"]]==["Quarry Max"],"a message read after the list was made is not cleared unseen")
ask(g,"undecided_all",until=T+10**9,confirm=True); check(all(t<=time.time() for t in g.undecided.values()) and lists(g)["counts"]["review"]==0,"a time in the future means now")

# leave, a copy is quiet, ask again, a new copy is asked about, leave again starts a new 30 days
g,rows=fresh(); k=g._review_key("Public",rows[3]["text"]); ask(g,"undecided",rows[3]); g.undecided[k]=T-29*86400
rows.append(row("Quarry Oz",rows[3]["text"],40,**HOP)); g._q_cache={}; quiet=lists(g)["counts"]["review"]
ask(g,"reopen",rows[3]); rows.append(row("Quarry Pip",rows[3]["text"].upper()+"!",30,**HOP)); g._q_cache={}
again=lists(g)["counts"]["review"]; ask(g,"undecided",rows[3])
check((quiet,again)==(3,6),f"a copy is quiet until you ask again, then it and a new copy are asked about ({quiet}, {again})")
check(g.undecided[k]>time.time()-60 and k not in g.review_again and len(g.undecided)==1,"leaving it again is one record with a fresh 30 days")
g.undecided[k]=T-31*86400; g._review_trim(); check(not g.undecided,"and it ends after 30")

# what counts as the same message
K=lambda t,c="Public": g._review_key(c,t)
check(K("Hello  there, all!")==K("hello there all") and K("Hello there all")!=K("Hello there all 2") and K("Hello there")!=K("Hello there","#trailchat"),"case, spacing and punctuation don't matter; words, numbers and channel do")
check(K("\U0001F44D")!=K("\u2764") and K("?")!=K("!!"),"messages without words are not all taken as one")
check(K("a "*59+"tail one")==K("a "*59+"tail one") and K("word "*20+"first end")!=K("word "*20+"other end"),"messages up to 120 characters are told apart by all of it")

# the secret: the same after a restart; lost or not kept, you are only asked again
g,rows=fresh(); ask(g,"undecided",rows[0]); save_now(g); f=dict(g.file_cfg)
g2=sg.SpamGuard(dict(f)); check(g2._review_key("Public",rows[0]["text"]) in g2.undecided,"the same question is recognised after a restart")
salt=os.path.splitext(f["state_file"])[0]+".undo-salt"; os.remove(salt)
g3=sg.SpamGuard(dict(f)); g3._q_rows=lambda d:(rows,"memory"); c=lists(g3)["counts"]
check(c["review"]==4 and c["undecided"]==0 and not g3.labels,"a lost secret: asked again, nothing answered for you")
g3._undo_salt=""; a=g3._review_key("Public","x y z"); g2._undo_salt=""
check(a==g3._review_key("Public","x y z") and a!=g2._review_key("Public","x y z"),"none can be kept: one for this run, never a guessable record")

# made once, however many ask for it first at the same moment
import threading
was=sys.getswitchinterval(); sys.setswitchinterval(1e-6); split=0
for _ in range(25):
    g=guard(mock()); got=[]; bar=threading.Barrier(8)
    def first(): bar.wait(); got.append(g.undo_salt)
    ths=[threading.Thread(target=first) for _ in range(8)]; [t.start() for t in ths]; [t.join() for t in ths]
    with open(os.path.splitext(g.file_cfg["state_file"])[0]+".undo-salt") as fh: split+=len(set(got))!=1 or got[0].hex()!=fh.read().strip()
sys.setswitchinterval(was)
check(split==0,f"a new install makes one secret, however many ask at once ({split} of 25 did not)")

# a flood of different messages, more than can be remembered
g,_=fresh(); g.UNDECIDED_KEEP=300; big=[row(f"Quarry N{i}",f"Flood words {i*7919} number {i}",60+i,**HOP) for i in range(400)]; g._q_rows=lambda d:(big,"memory")
r=ask(g,"undecided_all",confirm=True); g._q_cache={}; q=lists(g,limit=500)
check(len(g.undecided)==300 and q["counts"]["review"]==100 and "300" in r["message"] and "100" in r["message"],f"it keeps to its limit and says what still waits ({r['message']})")
check(min(x["ts"] for x in lists(g,"undecided",limit=500)["rows"])>max(x["ts"] for x in q["rows"]),"the newest are the ones cleared")
n=len(g.undecided); g._q_rows=lambda d:(big+[row(f"Quarry Z{i}",f"More {i} and {i*31}",1,**HOP) for i in range(300)],"memory"); g._q_cache={}; lists(g); g.to_review()
check(len(g.undecided)==n,"messages arriving never touch the record; only your own presses do")

# two at once, and a write that fails
g,rows=fresh(); errs=[]
def press(v):
    try: ask(g,v,rows[0] if v in ("undecided","reopen") else None,**({"confirm":True} if v=="undecided_all" else {}))
    except Exception as e: errs.append(repr(e))
def saver():
    try:
        for _ in range(40):
            with g.lock: json.dumps(g.state_dict(),default=str)
    except Exception as e: errs.append(repr(e))
ths=[threading.Thread(target=press,args=(v,)) for v in ["undecided_all","undecided","reopen"]*6+["undecided_all"]*2]+[threading.Thread(target=saver)]
[t.start() for t in ths]; [t.join() for t in ths]
ask(g,"undecided_all",confirm=True); g._q_cache={}
check(not errs and len(g.undecided)==3 and not set(g.undecided)&set(g.review_again) and lists(g)["counts"]["review"]==0,f"presses at the same moment leave one clean record each ({errs[:2]}, {len(g.undecided)})")
g,rows=fresh(); save_now(g); before=sides(g)
import tempfile
blocked=os.path.join(tempfile.mkdtemp(prefix="sg-und-"),"notafolder"); open(blocked,"w").close()
g.evidence=sg.EvidenceLog(os.path.join(blocked,"log")); r=ask(g,"undecided_all",confirm=True); g.evidence.flush(force=True); g.evidence=None
check(r["ok"] and len(g.undecided)==3 and sides(g)==before,"an evidence log that can't be written doesn't stop it or half apply it")
g4=sg.SpamGuard(dict(g.file_cfg)); check(not g4.undecided and not g4.labels,"not saved yet when the power goes: the whole press is lost, never half of it")

# a restored backup of answers
g,rows=fresh(); ask(g,"undecided",rows[2]); ask(g,"undecided",rows[3]); h,_=fresh(); ask(h,"spam",rows[2],confirm=True); b=h.export_backup()
g.import_backup(b); g._q_cache={}; c=lists(g)["counts"]
check(c["reviewed"]==1 and c["undecided"]==1 and "undecided" not in b,f"restoring answers keeps what is undecided here, an answer in it wins, and the backup holds none of these ({c})")

# only well-formed questions
for bad in ({"text":["x"]},{"text":"x"*1001},{"text":"   "},{"text":"ok","channel":{"a":1}},{"text":"ok","channel":"#"*201}):
    n=len(g.undecided)
    try: g.give_verdict(dict({"verdict":"undecided"},**bad)); check(False,f"refused: {str(bad)[:40]}")
    except ValueError: check(len(g.undecided)==n,"")

# and only with the access key
import urllib.request, urllib.error
g,rows=fresh(listen_api_key="MADEUP-PAGE-KEY-0005"); srv=sg.QuietServer(("127.0.0.1",0),sg.make_handler(g)); threading.Thread(target=srv.serve_forever,daemon=True).start()
def web(v,**h):
    rq=urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}/verdict",data=json.dumps({"verdict":v,"confirm":True,"text":"x"}).encode(),method="POST",headers=dict({"Content-Type":"application/json"},**h))
    try: return urllib.request.urlopen(rq,timeout=10).status
    except urllib.error.HTTPError as e: return e.code
codes=[web(v) for v in ("undecided","reopen","undecided_all","reopen_all")]
check(codes==[401]*4 and not g.undecided,f"all four are refused without the access key ({codes})")
check(web("undecided_all",**{"X-API-Key":"MADEUP-PAGE-KEY-0005"})==200 and len(g.undecided)==3,"and work with it"); srv.shutdown()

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
