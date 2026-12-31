# 6.94.1: a hold SpamGuard set because of an answer ends with that answer: taken back, changed, before or after a
# restart, and for other names held along with it. A hold that has another reason stays. Made-up names and messages.
import json, logging, sys, threading, time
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
    m=mock(); g=guard(m,**dict(dict(auto_timeout=True,public_bots=True,public_bots_log_only=False,text_sense=True,text_sense_log_only=False),**k)); g.apply_settings({"mode":"protect"})
    g.known[N]=[T-60*86400,T-600,90]; g.homes[N]={"C4":40,"E1":9}; g.poll_once(); return m,g
def run(g,n=2):
    for _ in range(n): g.last_sync=0; g.sync_pending=True; g.poll_once()
def say(m,g,who,text): m.add(who,text,PATH); run(g,1); return g.events[-1]
def answer(g,e,v,**k): return g.give_verdict(dict({"verdict":v,"sender":e.sender,"text":e.text,"packet":e.packet,"path":">".join(e.path),"channel":"Public","status":"genuine","confirm":True},**k))
def out(g): return sorted(b["who"] if b["kind"]=="imposter" else b["value"] for b in g.blocks.values() if b.get("source")=="timeout")   # a name it knew is held by the way in (6.95.0)
def restart(g): save_now(g); return sg.SpamGuard(dict(g.file_cfg))

for who in (N,NEW):
    for back in ("none","not_spam"):
        for again in (False,True):
            t=f"{who}, Spam then {back}{', restarted in between' if again else ''}"
            m,g=make(); e=say(m,g,who,"good evening from the quarry, clear skies here")
            answer(g,e,"spam"); run(g); check(out(g)==[who],f"{t}: held first {out(g)}")
            h=say(m,g,who,"anyone hearing me on the old mast tonight"); check(bool(h.matched),f"{t}: messages held meanwhile")
            if again: g=restart(g); check(out(g)==[who],f"{t}: still held after the restart")
            r=answer(g,e,back); check(out(g)==[],f"{t}: the hold ends at once")
            if back=="none": check("no longer timed out" in r["message"],f"{t}: and says so: {r['message']}")
            run(g,3); check(out(g)==[],f"{t}: and doesn't come back")
            check(not say(m,g,who,"back again, testing the new antenna here").matched,f"{t}: the next message goes through")
            check(g.standing(who)[0]==("settled" if who==N else "learning"),f"{t}: stands as before {g.standing(who)[0]}")
            g=restart(g); run(g); check(out(g)==[],f"{t}: nor after a restart")

# two answers: the hold rests on the one still standing
m,g=make(); a=say(m,g,NEW,"first odd message from the quarry gate"); b=say(m,g,NEW,"second odd message from the quarry gate")
answer(g,a,"spam"); answer(g,b,"spam"); run(g); answer(g,a,"none"); run(g)
check(out(g)==[NEW],"one of two Spam answers taken back: still held"); answer(g,b,"none"); check(out(g)==[],"both taken back: let go")

# names held for sending the same message go free with it, or stay when another marked name sent it too
for second in (False,True):
    m,g=make(); e=[say(m,g,n,LONG) for n in ("Quarry One","Quarry Two","Quarry Three")]
    answer(g,e[0],"spam")
    if second: answer(g,e[1],"spam")
    run(g); held=out(g); check("Quarry One" in held,"the marked name is held")
    timed=[n for n in held if n!="Quarry One"]
    answer(g,e[0],"none"); run(g)
    if second: check("Quarry Two" in out(g),"another name you marked stays held")
    else: check(bool(timed) and out(g)==[],f"names held along with it go free too {timed} {out(g)}")

# stopped again and again for its own behaviour: your answer isn't the only reason, so it stays
m,g=make(); e=say(m,g,NEW,"an odd message from the quarry gate"); g.offences[NEW]=[time.time()-60*i for i in range(1,g.REPEAT_OFFENCES+1)]
answer(g,e,"spam"); run(g); check(out(g)==[NEW],"a repeat offender is held"); answer(g,e,"none"); run(g); check(out(g)==[NEW],"and stays held when the Spam answer goes")

# Not spam on a message the hold itself stopped
m,g=make(); e=say(m,g,NEW,"an odd message from the quarry gate"); answer(g,e,"spam"); run(g)
h=say(m,g,NEW,"is anyone about near the quarry tonight"); check(bool(h.matched),"held by the time-out")
answer(g,h,"not_spam",status="held",matched=h.matched); check(out(g)==[],"Not spam on a held message ends the hold on that name"); run(g,3)
check(out(g)==[],"and it isn't made again"); check(not say(m,g,NEW,"thanks, all good at the quarry now").matched,"the next message goes through")

# left over from an earlier version (no note of why): someone SpamGuard knows is let go by itself, a stranger isn't
m,g=make()
for n in (N,NEW): g._add_block(f"timeout:{n}","burst",n,"You marked this name as spam","timeout",channel="Public",ttl=6*3600,from_ts=time.time())
g=restart(g); run(g); check(out(g)==[NEW],f"a time-out left on a regular ends by itself, others run out {out(g)}")

# switched off while someone is held: taking the answer back still frees them
m,g=make(); e=say(m,g,NEW,"an odd message from the quarry gate"); answer(g,e,"spam"); run(g); g.apply_settings({"auto_timeout":False}); answer(g,e,"none"); check(out(g)==[],"works with time-outs switched off since")
# a hold you made yourself is yours
m,g=make(); e=say(m,g,NEW,"an odd message from the quarry gate"); g._add_block("mine","burst",NEW,"yours","manual",channel="Public",ttl=3600,from_ts=time.time())
answer(g,e,"spam"); run(g); answer(g,e,"none"); check("mine" in g.blocks,"a hold you made yourself stays")
# the other automatic holds on one name: ended by the answer that set them off going, or by Not spam on what they stopped
m,g=make(); e=say(m,g,NEW,"an odd message from the quarry gate"); answer(g,e,"spam"); g.cfg["auto_timeout"]=False
g._add_block("sense:q","repeat","odd message from the quarry","reads like spam","sense",channel="Public",ttl=3600,from_ts=time.time(),extra={"who":NEW}); g._offence(NEW,time.time())
answer(g,e,"none"); check("sense:q" not in g.blocks and NEW not in g.offences,"a hold for reading like what you marked goes when the mark does")
for src,kind,val,ex in (("pubbot","burst",NEW,None),("sense","repeat","antenna on the quarry roof",{"who":NEW})):
    m,g=make(); g._add_block("auto:q",kind,val,"made up",src,channel="Public",ttl=3600,from_ts=time.time(),extra=ex); run(g)
    h=say(m,g,NEW,"new antenna on the quarry roof today"); check(h.matched=="auto:q",f"{src}: held")
    answer(g,h,"not_spam",status="held",matched=h.matched); check("auto:q" not in g.blocks,f"{src}: Not spam ends it")
    m,g=make(); g._add_block("auto:q",kind,val,"made up",src,channel="Public",ttl=3600,from_ts=time.time(),extra=ex)
    g.give_verdict({"verdict":"not_spam","sender":"Quarry Other","text":"x marks the quarry","packet":"zz","path":"C4","channel":"Public","status":"held","matched":"auto:q","confirm":True})
    check("auto:q" in g.blocks,f"{src}: an answer about someone else doesn't")
A,B,C="Quarry One","Quarry Two","Quarry Three"
def why(g): return {b["value"]:b.get("for") for b in g.blocks.values() if b.get("source")=="timeout"}
def rules(m,who): return [r for r in m.policy["policy_engine"]["rules"] if r["then"].get("action")=="drop" and any(c.get("field")=="channel_sender" and c.get("op")=="equals" and c.get("value")==who for c in r["if"].get("all",[r["if"]]))]
# more than one reason, whenever the second one turned up: the hold never lapses, not even until the next check
for when in ("before the check","after the hold","on the held name itself"):
    m,g=make(); e=[say(m,g,n,LONG) for n in (A,B,C)]; answer(g,e[0],"spam"); i=2 if when.startswith("on") else 1
    if when.startswith("before"): answer(g,e[i],"spam")
    run(g)
    if not when.startswith("before"): answer(g,e[i],"spam")
    ids={b["value"]:b["id"] for b in g.blocks.values() if b.get("source")=="timeout"}
    answer(g,e[0],"none"); check({B,C}<=set(out(g)),f"second reason {when}: still held straight after {out(g)}")
    check(all(b["id"]==ids[b["value"]] for b in g.blocks.values() if b.get("source")=="timeout"),f"second reason {when}: the same hold, not a new one")
    check(why(g)[C]==[[B,C][i-1]] or [B,C][i-1] in why(g)[C],f"second reason {when}: rests on what is left {why(g)}")
    g=restart(g); run(g); check({B,C}<=set(out(g)),f"second reason {when}: and after a restart"); answer(g,e[i],"none"); check(out(g)==[],f"second reason {when}: all let go with the last one {out(g)}")
m,g=make(); e=[say(m,g,n,LONG) for n in (A,B)]; answer(g,e[0],"spam"); run(g); g.offences[B]=[time.time()-60*i for i in range(1,g.REPEAT_OFFENCES+1)]; answer(g,e[0],"none"); check(B in out(g),"stopped for its own repeating since: stays held")

# a restart part way through: before the hold is lifted in openHop, or before the undo was saved at all
m,g=make(); e=say(m,g,NEW,"an odd message from the quarry gate"); answer(g,e,"spam"); run(g); check(bool(rules(m,NEW)),"openHop has the rule")
save_now(g); early=sg.SpamGuard(dict(g.file_cfg)); real=g._api
def down(meth,path,*a,**k):
    if path=="/api/policy": raise OSError("openHop is restarting")
    return real(meth,path,*a,**k)
g._api=down
try: answer(g,e,"none")
except OSError: pass
save_now(g); check(bool(rules(m,NEW)),"undone and saved, openHop not told yet")
h=sg.SpamGuard(dict(g.file_cfg)); run(h); check(out(h)==[] and not rules(m,NEW),"restart there: the hold stays gone and openHop's rule goes"); run(h,3); check(out(h)==[],"and stays gone")
check(out(early)==[NEW],"power lost before the undo was saved: answer and hold are both still there"); answer(early,e,"none"); run(early); check(out(early)==[] and not rules(m,NEW),"and taking it back again works")

# back and forth on one message, and on two, with checks and restarts between: nothing piles up
import random
for seed in range(12):
    R=random.Random(seed); m,g=make(); e=[say(m,g,NEW,t) for t in ("an odd message from the quarry gate","another odd message from the quarry gate")]; st={}
    for i in range(14):
        k=R.randrange(2); v=R.choice(["spam","none","not_spam"]); answer(g,e[k],v,**({"trust":"none"} if v=="not_spam" else {})); st[k]=v; run(g,R.randrange(3))
        if R.random()<.2: g=restart(g)
        want="spam" in st.values(); run(g,1); check((out(g)==[NEW])==want,f"back and forth {seed}.{i}: held only while a Spam answer stands {st} {out(g)}")
        check(sum(b.get("source")=="timeout" for b in g.blocks.values())<=1,"never two time-outs on one name")
    for x in e: answer(g,x,"none")
    run(g,2); check(out(g)==[] and NEW not in g.spam_marked and not rules(m,NEW),f"back and forth {seed}: nothing left {out(g)}")

# checks running flat out in another thread while answers are given and taken back
m,g=make(); e=[say(m,g,n,LONG) for n in (A,B,C)]; stop=threading.Event(); errs=[]; swi=sys.getswitchinterval(); sys.setswitchinterval(1e-5)
def checks():
    while not stop.is_set():
        try: g.last_sync=0; g.sync_pending=True; g.poll_once()
        except Exception as x: errs.append(repr(x)[:120])
def saves():
    while not stop.is_set():
        try: g._save_state(force=True)
        except Exception as x: errs.append(repr(x)[:120])
        time.sleep(.01)
ts=[threading.Thread(target=f,daemon=True) for f in (checks,checks,saves)]; [t.start() for t in ts]; late=0; seen=0
for i in range(60):
    answer(g,e[0],"spam"); time.sleep(.004*(i%5)); t0=time.time()
    while i%5==4 and not out(g) and time.time()-t0<10: time.sleep(.002)   # let a check get there first, however slow the machine
    seen+=bool(out(g)); answer(g,e[0],"none")
    for _ in range(4): late+=bool(out(g)); time.sleep(.002)
stop.set(); [t.join(20) for t in ts]; sys.setswitchinterval(swi)
check(seen>5,f"the race was real: held {seen} times of 60"); check(not late and not errs,f"no check makes a hold from an answer already taken back ({late}) {errs[:2]}")
run(g,2); check(out(g)==[] and not rules(m,A),"openHop ends up without the rule too"); g=restart(g); run(g); check(out(g)==[],"and after a restart")

# a check that is already sending its rules when the undo comes: openHop is put right by the next one
m,g=make(); e=say(m,g,NEW,"an odd message from the quarry gate"); answer(g,e,"spam"); g.last_sync=0; g.sync_pending=True
real=g._api
def slow(meth,path,*a,**k):
    if meth=="POST" and path=="/api/policy" and not done: done.append(1); answer(g,e,"none")   # its own write lands first
    return real(meth,path,*a,**k)
done=[]; g._api=slow; g.poll_once(); g._api=real; check(bool(rules(m,NEW)),"the older write landed last"); check(done and out(g)==[] and g.sync_pending,"undone while the rules were on their way: another write is due")
g.last_sync=0; g.poll_once(); check(not rules(m,NEW),"and it takes the rule out")

# the newest word wins: Spam after a Not spam that freed them, and taking that Not spam back; a hold you removed stays removed
def freed():
    m,g=make(); e=say(m,g,NEW,"an odd message from the quarry gate"); answer(g,e,"spam"); run(g); h=say(m,g,NEW,"is anyone about near the quarry tonight"); answer(g,h,"not_spam",status="held",matched=h.matched,trust="none"); run(g); check(out(g)==[],"freed by Not spam"); return m,g,e,h
m,g,e,h=freed(); x=say(m,g,NEW,"buy gravel by the quarry gate right now"); answer(g,x,"spam"); run(g); check(out(g)==[NEW],"a newer Spam answer holds the name again")
m,g,e,h=freed(); g=restart(g); answer(g,h,"none"); run(g); check(out(g)==[NEW],"that Not spam taken back: the standing Spam answer counts again")
m,g=make(); e=say(m,g,NEW,"an odd message from the quarry gate"); f=say(m,g,NEW,"a fine message from the quarry gate"); answer(g,f,"not_spam",trust="none"); answer(g,e,"spam"); run(g)
g.action("unblock",{"key":next(k for k,b in g.blocks.items() if b.get("source")=="timeout")}); answer(g,f,"none"); run(g); check(out(g)==[],"a time-out you removed yourself stays removed")
# Not spam about someone held only for sharing words with a marked name
m,g=make(); e=[say(m,g,n,LONG) for n in (A,B)]; answer(g,e[0],"spam"); run(g); check(B in out(g),"held along with it"); answer(g,e[1],"not_spam",trust="none"); check(out(g)==[A],f"Not spam frees them at once, the marked name stays {out(g)}"); run(g,2); check(out(g)==[A],"and it lasts")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
