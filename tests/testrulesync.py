# openHop's rules always end up matching the last answer given: through failed writes, lost replies, answers given in the
# middle of a write, constant changes, and restarts with a write still owed. Made-up names and messages.
import json, logging, random, sys, time
from harness import *
logging.disable(logging.WARNING)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
T=time.time(); N="Quarry Ann"; NEW="Quarry Newby"; PATH=["C4","E1","77"]
LONG="Quarry giveaway tonight, free gravel for everyone at the yard"
def make(**k):
    m=mock(); g=guard(m,auto_timeout=True,**k); g.apply_settings({"mode":"protect"})
    g.known[N]=[T-60*86400,T-600,90]; g.homes[N]={"C4":40,"E1":9}; g.poll_once(); return m,g
def run(g,n=2):
    for _ in range(n): g.last_sync=0; g.sync_pending=True; g.poll_once()
def say(m,g,who,text): m.add(who,text,PATH); run(g,1); return g.events[-1]
def answer(g,e,v,**k): return g.give_verdict(dict({"verdict":v,"sender":e.sender,"text":e.text,"packet":e.packet,"path":">".join(e.path),"channel":"Public","status":"genuine","confirm":True},**k))
def out(g): return sorted(b["value"] for b in g.blocks.values() if b.get("source")=="timeout")
def restart(g): save_now(g); return sg.SpamGuard(dict(g.file_cfg))

def rules(m,who): return [r for r in m.policy["policy_engine"]["rules"] if r["then"].get("action")=="drop" and any(c.get("field")=="channel_sender" and c.get("op")=="equals" and c.get("value")==who for c in r["if"].get("all",[r["if"]]))]
def patch(g,fn):
    real=g._api
    g._api=lambda meth,path,*a,**k: fn(real,meth,path,a,k) if (meth,path)==("POST","/api/policy") else real(meth,path,*a,**k)
    return real
def down(*_): raise OSError("openHop is not answering")
def lost(real,meth,path,a,k): real(meth,path,*a,**k); raise OSError("the reply was lost")
def tell(g,e,v):
    try: answer(g,e,v)
    except OSError: pass
def tick(g):
    g.last_sync=0
    try: g.poll_once()
    except OSError: pass
def held():
    m,g=make(); e=say(m,g,NEW,"an odd message from the quarry gate"); answer(g,e,"spam"); run(g); check(bool(rules(m,NEW)),"held to begin with"); return m,g,e

m,g,e=held(); real=patch(g,down); tell(g,e,"none"); [tick(g) for _ in range(20)]
check(g.sync_pending and bool(rules(m,NEW)),"every write fails: the change is still owed"); g._api=real; tick(g); check(not rules(m,NEW),"openHop back: put right at the next check")

m,g,e=held(); real=patch(g,lost); tell(g,e,"none"); tick(g); g._api=real; tick(g); check(not rules(m,NEW) and out(g)==[],"written, but the reply was lost")

for again in (False,True):   # answered while an older write is on its way, which then lands last
    m,g=make(); e=say(m,g,NEW,"an odd message from the quarry gate"); answer(g,e,"spam"); done=[]
    def late(real,meth,path,a,k):
        if not done: done.append(1); answer(g,e,"none")
        return real(meth,path,*a,**k)
    real=patch(g,late); tick(g); g._api=real; check(done and bool(rules(m,NEW)) and g.sync_pending,"the older write landed last, another look is due")
    if again: g=restart(g)
    else: g.last_sync=time.time()-g.cfg["min_sync_seconds"]-1
    g.poll_once(); check(not rules(m,NEW) and out(g)==[],f"put right at the next check{' after a restart' if again else ''}")

m,g,e=held(); n=[0]; gone=[]   # something changes during every write
def busy(real,meth,path,a,k):
    r=real(meth,path,*a,**k); n[0]+=1
    g._add_block(f"mine{n[0]}","burst",f"Quarry Other{n[0]}","yours","manual",channel="Public",ttl=3600,from_ts=time.time()); g.sync_pending=True; return r
real=patch(g,busy); answer(g,e,"none")
for _ in range(25): tick(g); gone.append(not rules(m,NEW))
check(n[0]>=20 and all(gone),f"constant changes can't put it off ({n[0]} writes)"); g._api=real; run(g,2)
check(not g.sync_pending and all(rules(m,f"Quarry Other{i}") for i in range(1,n[0]+1)),"and it settles with every change in place")

wrong=0   # all of it at random, then quiet
for seed in range(25):
    R=random.Random(seed); m,g,e=held(); spam=True
    def odd(real,meth,path,a,k):
        x=R.random()
        if x<.3: down()
        return lost(real,meth,path,a,k) if x<.5 else real(meth,path,*a,**k)
    for _ in range(12):
        real=patch(g,odd)
        if R.random()<.5: spam=not spam; tell(g,e,"spam" if spam else "none")
        else: tick(g)
        g._api=real
        if R.random()<.2: g=restart(g)
    run(g,3); wrong+=bool(rules(m,NEW))!=spam or (out(g)==[NEW])!=spam
check(not wrong,f"25 random runs: openHop and SpamGuard match the last answer ({wrong} wrong)")

m,g,e=held(); patch(g,down); tell(g,e,"none"); save_now(g); seen=set()   # restarted again and again before it could be put right
for i in range(10):
    g=sg.SpamGuard(dict(g.file_cfg))
    if i<5: patch(g,down)
    tick(g); save_now(g); seen.add((len(out(g)),len(g.spam_marked),len(g.offences)))
ids=[r["id"] for r in m.policy["policy_engine"]["rules"]]
check(seen=={(0,0,0)} and not rules(m,NEW) and len(ids)==len(set(ids)),f"ten restarts: nothing comes back, nothing doubles {seen}")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
