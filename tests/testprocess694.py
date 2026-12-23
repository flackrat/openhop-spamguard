# 6.94.0, a check of the whole process: an answer taken back leaves nothing behind (before and after a restart), trust
# that has ended stays ended, an answer is one step, saves are complete, and nothing is started twice. Made-up data.
import copy, json, logging, os, sys, threading, time
from harness import *
logging.disable(logging.WARNING)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
T=time.time(); N="Quarry Ann"; LOOK="Qu\u0430rry \u0410nn"; TEXT="quarry lantern walk meets at seven by the old gate"
# what may differ: the story of what happened, clocks and counters
STORY={"activity","evidence_notes","note_seq","save_seq","trust_events","settings_history","undo_salt_id","suppressed","sentence_quiet","next_rule_id","rule_ids","engine_on_seen","daily"}
def snap(g):
    d={k:v for k,v in json.loads(json.dumps(g.state_dict(),default=str)).items() if k not in STORY}
    d["blocks"]={k:{x:y for x,y in b.items() if x!="ids"} for k,b in d["blocks"].items()}
    d["trust_on"]={n:sorted(c) for n,c in d["trust_on"].items()}; return d   # where a name is trusted, not when that was last said
def differs(a,b): return sorted(k for k in set(a)|set(b) if a.get(k)!=b.get(k))
def restart(g): save_now(g); return sg.SpamGuard(dict(g.file_cfg))
def make(trust=None,who=N):
    g=guard(mock()); g.known[N]=[T-60*86400,T-60,80]; fam=g.name_family(N)
    g.homes[fam]={"C4":30,"9D":12}; g.homes[N]={"C4":30,"9D":12}
    g.dirs[fam]={"who":N,"h":{"C4":30,"9D":12},"all":{"C4":30,"9D":12,"E1":30},"p":{"C4>E1":30},"n":42,"last":T-60,"pend":{},"bad":[],"auto":[],"copies":[],"dd":[20800],"up":""}
    g._add_block("h1","hop","AB","made-up","burst",ttl=3600,from_ts=T)
    if trust: g._grant_trust(who,"Public",trust,"p0")
    return g if trust is None else restart(g)
def answer(g,v,who=N,path="C4>AB>CD",n=1,**k): return g.give_verdict(dict({"verdict":v,"sender":who,"text":TEXT,"packet":f"pk{n}","path":path,"channel":"Public","status":"genuine","confirm":True},**k))
# 1. every answer, on every kind of name, taken back
left=[]; cases=0
for v in ("spam","not_spam","spoofed","bot"):
    for who in (N,LOOK,"Quarry New"):
        for trust in (None,"channel","everywhere"):
            for path in ("AB>CD>EF","C4>E1>77"):
                for st in ({"status":"genuine"},{"status":"held","matched":"h1"}):
                    for off in (False,True):
                        g=make(trust,who); g=g if trust else restart(g); a=snap(g)
                        extra=dict(st,**({"trust":"channel"} if v=="not_spam" else {}))
                        answer(g,v,who,path,**extra)
                        if off: g=restart(g)
                        r=answer(g,"none",who,path,**st); cases+=1
                        d=differs(a,snap(g))
                        if d or not r["ok"]: left.append((v,who==N,trust,path,st["status"],"restart" if off else "",d))
check(not left,f"{cases} answers taken back leave nothing behind ({len(left)} did: {left[:4]})")
# 2. a real person, marked by a slip
g=make(); before=g.standing(N)[0]; answer(g,"spam",path="C4>E1>77"); mid=g.standing(N)[0]; r=answer(g,"none",path="C4>E1>77")
check((before,mid,g.standing(N)[0])==("settled","watch","settled") and g.settled(N) and "no longer on watch" in r["message"],f"a regular marked as spam by a slip is a regular again ({before}, {mid}, {g.standing(N)[0]}: {r['message']})")
g=make("everywhere"); answer(g,"spam",path="C4>E1>77"); check(N not in g.allow_senders,"a Spam answer still ends trust")
r=answer(restart(g),"none",path="C4>E1>77"); check("trusted again" in r["message"],"and taking it back gives the trust back, after a restart too")
# 3. what happened since is kept, and only this answer's part goes
g=make(); answer(g,"spam",n=1,path="C4>E1>77"); answer(g,"spam",n=2,path="C4>E1>77"); answer(g,"none",n=2,path="C4>E1>77")
check(g.mark_counts[N][0]==1 and len(g.spam_marked[N])==1 and N in g.on_watch and g.spam_texts,"one of two Spam answers taken back: the other still stands")
answer(g,"none",n=1,path="C4>E1>77"); check(N not in g.mark_counts and N not in g.spam_marked and not g.spam_texts,"both taken back: nothing left")
g=make(); answer(g,"spam",path="C4>E1>77"); g.on_watch[N]["last_hold"]=T+500; g.on_watch[N]["why"]="Held for repeating"; answer(g,"none",path="C4>E1>77")
check(N in g.on_watch,"put on watch for something else since: stays on watch")
g=make(); g.put_on_watch(N,"Put on watch by you",T-9000); w=copy.deepcopy(g.on_watch[N]); answer(g,"spam",path="C4>E1>77"); answer(g,"none",path="C4>E1>77")
check(g.on_watch.get(N)==w,"on watch before the answer: back to exactly that")
g=make(); answer(g,"spam",path="C4>E1>77"); answer(g,"not_spam",path="C4>E1>77",trust="none"); check(g.mark_counts[N][:2]==[0,1] and N not in g.on_watch,"changed from Spam to Not spam: counted once, as Not spam")
g=make(); answer(g,"spam",path="C4>E1>77"); answer(g,"spam",path="C4>E1>77"); check(g.mark_counts[N][0]==1,"the same answer twice counts once")
r=answer(make(),"none"); check(r["ok"] and "undone" not in r["message"],"nothing to take back: says no more than that")
# 4. an answer from before this version, with no record of what it did
g=make(); a=snap(g); answer(g,"spam",path="C4>E1>77"); g.verdict_done.clear(); g=restart(g); answer(g,"none",path="C4>E1>77")
check(not differs(a,snap(g)),f"an older answer is taken back too ({differs(a,snap(g))})")
# 5. trust that has ended stays ended
back=[]
for how in ("everywhere","channel"):
    for op,b in (("unallow_sender",{"sender":N}),("forget_known",{"name":N}),("watch",{"name":N,"on":True}),("watch_many",{"names":[N]}),("bot",None),("spam",None)):
        g=make(how); answer(g,op,path="C4>E1>77") if b is None else g.action(op,b)
        now=(N in g.allow_senders,sorted(g.trust_on.get(N,()))); g=restart(g); then=(N in g.allow_senders,sorted(g.trust_on.get(N,())))
        if now!=then or (op!="bot" and any(now[1:]+(now[0],)) ): back.append((how,op,now,then))
check(not back,f"a restart never brings back trust you ended ({back})")
g=make("everywhere"); g.allow_senders.discard(N); g=restart(g); check(N not in g.allow_senders,"nor trust ended by an earlier version that left its record open")
g=make("everywhere"); check(N in restart(g).allow_senders,"trust you still give is kept")
# 6. one step at a time
was=sys.getswitchinterval(); sys.setswitchinterval(1e-6)
g=make(); g.poll_once(); errs=[]; stop=time.time()+6
def run(f):
    def go():
        while time.time()<stop:
            try: f()
            except Exception as e: errs.append(f"{f.__name__}: {e!r}"[:120])
    return threading.Thread(target=go)
i=[0]
def answers():
    i[0]+=1; answer(g,("spam","bot","not_spam","none")[i[0]%4],f"Quarry N{i[0]%9}",n=i[0]%9,trust="none") if i[0]%4 in (2,) else answer(g,("spam","bot","not_spam","none")[i[0]%4],f"Quarry N{i[0]%9}",n=i[0]%9)
def pages(): sg.steady(g,g.people,{"show":"all"}); sg.steady(g,g.diagnostics)
def saves(): g._save_state(force=True)
def rules():
    with g.lock: g.build_rules()
ths=[run(f) for f in (answers,answers,pages,pages,saves,rules)]; [t.start() for t in ths]; [t.join() for t in ths]
sys.setswitchinterval(was)
check(not errs and not getattr(g,"_save_failures",0),f"answers, pages, saves and rules at the same moment all succeed ({errs[:3]}, {getattr(g,'_save_failures',0)} failed saves)")
a=snap(g); d=[k for k in differs(a,snap(restart(g))) if k not in ("fg_week","dirs")]; check(not d,f"and the last save holds all of it ({d})")
def broken(): raise RuntimeError("something else")
try: sg.steady(g,broken); check(False,"any other error is still an error")
except RuntimeError: check(True,"")
# 7. a checking loop stuck holding the lock can't stop the watchdog's save
g=make(); g.SAVE_LOCK_WAIT=0.3; hold=threading.Event(); done=threading.Event()
def stuck():
    with g.lock: hold.set(); done.wait(20)
t=threading.Thread(target=stuck); t.start(); hold.wait(); t0=time.time(); s=threading.Thread(target=lambda: g._save_state(force=True)); s.start(); s.join(10)
check(not s.is_alive() and time.time()-t0<8 and not getattr(g,"_save_failures",0),f"a save goes ahead when the loop is stuck ({time.time()-t0:.1f} s)"); done.set(); t.join()
# 8. LinkGuard is started once
real=sg.LinkGuard.__init__; many=0; sys.setswitchinterval(1e-6)
for _ in range(12):
    g=guard(mock()); g.cfg["linkguard"]=True; made=[]; bar=threading.Barrier(6)
    def init(self,*a,**k): made.append(1); k["download"]=False; real(self,*a,**k)
    sg.LinkGuard.__init__=init
    def first(): bar.wait(); g._lg()
    ths=[threading.Thread(target=first) for _ in range(6)]; [t.start() for t in ths]; [t.join() for t in ths]; many+=len(made)!=1
sg.LinkGuard.__init__=real; sys.setswitchinterval(was)
check(many==0,f"six requests at once start one LinkGuard, with one download ({many} of 12 did not)")
# 9. saved records are checked when read
c=sg.SpamGuard._undo_clean
check(c({"mark":"x","at":1})=={} and c({"mark":"spam","at":float("nan")})=={} and c({"lost":{"Public":"x"}})=={} and c({"way":["a"]})=={} and c({"watch":{"since":1}})=={} and c({"block":5,"let_in":""})=={},"damaged parts are left out")
check(c({"mark":"spam","at":1.0,"lost":{"*":1.0},"block":"b"},here=False)=={"block":"b"},"a backup from elsewhere can't give trust or marks")
print(f"testprocess694: {ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
