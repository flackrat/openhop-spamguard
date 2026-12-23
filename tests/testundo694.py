# 6.94.0: answers about one name stack. Taking one back, in any order and after any restart, removes what that answer did
# and nothing else: other answers stand, and what you decided since wins. Then random histories, checked against a
# SpamGuard that was only ever given the answers still standing. Made-up names and messages.
import collections, random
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
def st(g): return dict(all=N in g.allow_senders,on=sorted(g.trust_on.get(N,())),watch=N in g.on_watch,marks=g.mark_counts.get(N,[0,0])[:2],stand=g.standing(N)[0],blocks=sorted(k.split(":")[0] for k in g.blocks if k!="h1"))
def show(t,g,want): s=st(g); bad={k:(s[k],v) for k,v in want.items() if s[k]!=v}; check(not bad,f"{t.strip()} {bad}")
P="C4>E1>77"
def two(g): g.extra_channels["#trailchat"]=sg.hashtag_secret("trailchat"); g.rebuild_cfg(); return g
g=make("everywhere"); answer(g,"spam",n=1,path=P); answer(g,"spam",n=2,path=P); answer(g,"none",n=1,path=P); show("two Spam, first taken back: no trust while the other stands",g,dict(all=False,marks=[1,0])); answer(g,"none",n=2,path=P); show("  then the second: trust back",g,dict(all=True,marks=[0,0]))
g=make(); answer(g,"spam",n=1,path=P); answer(g,"spam",n=2,path=P); answer(g,"none",n=1,path=P); show("two Spam, first back: still on watch",g,dict(watch=True)); answer(g,"none",n=2,path=P); show("  then second: off watch",g,dict(watch=False,stand="settled"))
g=make("everywhere"); answer(g,"spam",path=P); g.action("forget_known",{"name":N}); answer(g,"none",path=P); show("Spam, Forget, take back: Forget stands",g,dict(all=False))
g=make("everywhere"); answer(g,"spam",path=P); g.action("watch",{"name":N,"on":True}); answer(g,"none",path=P); show("Spam, put on watch, take back: watch stands",g,dict(all=False,watch=True))
g=make(); answer(g,"not_spam",trust="channel",path=P); g.action("allow_sender",{"sender":N}); answer(g,"none",path=P); show("Not spam, Trust everywhere, take back: your trust stands",g,dict(all=True))
g=two(make()); answer(g,"not_spam",n=1,trust="channel",path=P); answer(g,"not_spam",n=2,trust="channel",path=P,channel="#trailchat"); answer(g,"none",n=1,path=P); show("Not spam on two channels, one back: the other stays",g,dict(on=["#trailchat"]))
g=make(); answer(g,"not_spam",n=1,trust="channel",path=P); answer(g,"not_spam",n=2,trust="channel",path=P); answer(g,"none",n=1,path=P); show("Not spam twice, one back: trust stands",g,dict(on=["Public"])); answer(g,"none",n=2,path=P); show("  both back: gone",g,dict(on=[]))
g=make(); answer(g,"bot",n=1,path=P); answer(g,"bot",n=2,path=P); answer(g,"none",n=1,path=P); show("Bot twice, one back: hold stands",g,dict(blocks=["botmark"])); answer(g,"none",n=2,path=P); show("  both back: gone",g,dict(blocks=[]))
g=make(); w="Quarry New"; answer(g,"spam",w,n=1,path=P); answer(g,"spam",w,n=2,path=P); b=len(g.blocks); answer(g,"none",w,n=1,path=P); check(len(g.blocks)==b,"Spam on two copies, one back: its words stay held"); answer(g,"none",w,n=2,path=P); check(len(g.blocks)==1,"both back: released")
g=make(); answer(g,"spam",n=1,path=P); answer(g,"spam",n=2,path=P); [answer(g,"none",n=1,path=P) for _ in range(3)]; show("taken back three times counts once",g,dict(marks=[1,0]))
g=make("everywhere"); answer(g,"spam",path=P)
for _ in range(4): g=restart(g)
answer(g,"none",path=P); show("four restarts between",g,dict(all=True,watch=False,marks=[0,0]))
g=make(); answer(g,"spam",n=1,path=P); answer(g,"spam",n=2,path=P); g.verdict_done.clear(); g=restart(g); answer(g,"none",n=1,path=P); show("older answers, same second: the other stands",g,dict(marks=[1,0],watch=True)); answer(g,"none",n=2,path=P); show("  both",g,dict(marks=[0,0],watch=False))
g=make("channel"); answer(g,"bot",path=P); g.action("forget_known",{"name":N}); answer(g,"none",path=P); show("Bot, Forget, take back: Forget stands",g,dict(on=[],all=False))

# random histories
KEEP=("allow_senders","trust_on","on_watch","mark_counts","spam_marked","spam_texts","blocks","labels","bot_marks","reviewed_names","route_log","dirs","genuine_marks")
def view(g):
    d=snap(g); o={k:d.get(k) for k in KEEP}
    o["on_watch"]={n:(w["why"],w["need"],w["times"]) for n,w in o["on_watch"].items()}; o["mark_counts"]={n:v[:2] for n,v in o["mark_counts"].items()}
    o["spam_marked"]={n:len(v) for n,v in o["spam_marked"].items()}; o["spam_texts"]=sorted(o["spam_texts"]); o["genuine_marks"]=len(o["genuine_marks"]); o["reviewed_names"]=sorted(o["reviewed_names"])
    o["blocks"]=sorted((b["kind"],str(b["value"])[:40],b["source"],str(b.get("channel"))) for b in o["blocks"].values()); o["bot_marks"]={n:sorted(v["k"]) for n,v in o["bot_marks"].items()}
    o["route_log"]={k:{w:sorted(v[w]) for w in ("spam","spoof","known")} for k,v in o["route_log"].items()}; o["dirs"]={k:sorted(v["bad"]) for k,v in o["dirs"].items()}
    return o
TX=[TEXT,"morning all from the quarry, anyone about today","weather at the ridge is clear and cold tonight"]
def start(who,trust):
    g=make(trust,who); g.extra_channels["#trailchat"]=sg.hashtag_secret("trailchat"); g.rebuild_cfg(); g.engine_on_seen=True; return g
def give(g,a):
    v,who,n,tx,path,ch,stt,tr=a; b={"verdict":v,"sender":who,"text":TX[tx],"packet":f"pk{n}","path":path,"channel":ch,"status":stt,"confirm":True}
    if stt=="held": b["matched"]="h1"
    if v=="not_spam": b["trust"]=tr
    g.give_verdict(b)
bad=collections.Counter(); seeds=[]; soft=collections.Counter(); ex={}; N_=90
for seed in range(N_):
    R=random.Random(seed); who=R.choice([N,N,LOOK,"Quarry New"]); trust=R.choice([None,"channel","everywhere"])
    A=[(R.choice(["spam","spam","not_spam","spoofed","bot"]),who,i,R.randrange(3),R.choice(["C4>E1>77","AB>CD>EF"]),R.choice(["Public","Public","#trailchat"]),R.choice(["genuine","held"]),R.choice(["none","channel","everywhere"])) for i in range(R.randint(2,5))]
    g=start(who,trust); live=[]; log=[]
    def undo(a): give(g,("none",)+a[1:]); live.remove(a); log.append(("undo",a[2]))
    for a in A:
        give(g,a); live.append(a); log.append((a[0],a[2],a[3],a[5],a[6],a[7] if a[0]=="not_spam" else ""))
        if R.random()<.25: g=restart(g); log.append("restart")
        if live and R.random()<.3: undo(R.choice(live))
    while live and R.random()<(1 if seed%3 else .6): undo(R.choice(live))
    f=start(who,trust); [give(f,a) for a in live]
    x,y=view(g),view(f)
    if live:   # some still stand: what a standing answer did depends on what was known then, but trust never does
        x,y=({k:v[k] for k in ("allow_senders","trust_on","labels","mark_counts","bot_marks")} for v in (x,y))
    d={k:(x[k],y[k]) for k in x if x[k]!=y[k]}
    if d: seeds.append((seed,sorted(d)))
    for k in d: bad[k]+=1; ex.setdefault(k,(seed,who,trust,log,d[k]))
check(not ex,f"{N_} random histories end where they should ({[(k,v[0]) for k,v in ex.items()]})")
print(f"testundo694: {ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
