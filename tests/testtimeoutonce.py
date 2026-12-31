# Automatic time-outs hold a spammer, not somebody whose radio resends: one message sent again in one go is one offence, people
# it knows only have the repeats held, and what a time-out is for buys one of them. All names and messages are made up.
import sys, logging, random
from harness import *
logging.disable(logging.CRITICAL)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
REAL=time.time; START=int(REAL())//3600*3600+300; T=[START]; time.time=lambda: T[0]
random.seed(7)
CHAT=[f"{a} {b} {c}" for a in ("the kettle is on","walked the dog","mended the fence","rain again") for b in ("by the old mill","near the depot","up at the quarry","down the lane") for c in ("this morning","after lunch","as usual","for once","with my brother")]
random.shuffle(CHAT)
def turn(g): g.last_sync=0; g.sync_pending=True; g.poll_once()
def make(known=0, **kw):
    m=mock(); g=guard(m, **{"auto_timeout":True,"vary_limits":False,"known_min_msgs":3,"known_min_minutes":60,"slow_repeat":True,"slow_repeat_max":2,"slow_repeat_window_seconds":72000,**kw}); g.apply_settings({"mode":"protect"}); T[0]+=1
    if known: g.known["Quarry Real"]=[T[0]-20*86400, T[0]-3600, known]; g.homes["Quarry Real"]={"B7":40}
    turn(g); return m,g
def say(m,g,n,t,way="B7",step=30): m.add(n,t,[way,"9E","2F"]); turn(g); T[0]+=step; turn(g)
def outs(g): return [b for b in g.blocks.values() if b.get("source")=="timeout"]
def later(g,secs):
    end=T[0]+secs
    while T[0]<end: T[0]=min(end,T[0]+900); turn(g)
LONG="@[Quarry Bob] can your new aerial really reach 10quarry on an windy  days across the lake when all are together "

# somebody's radio sends one message six times in three minutes, some copies with a full stop
m,g=make(known=60)
for i in range(8): say(m,g,"Quarry Real",CHAT.pop(),step=400)
for i in range(6): m.add("Quarry Real",LONG+("," if i in (2,3,5) else ""),["B7","9E","2F"]); T[0]+=30
turn(g); turn(g)
check(len(g.offences.get("Quarry Real",()))==1, f"one message resent in one go is one offence ({len(g.offences.get('Quarry Real',()))})")
check(not g.repeat_offender("Quarry Real") and g.is_known("Quarry Real") and not outs(g), "so they are still known, and not timed out")
check(m.decide("Quarry Real",LONG,["B7","9E","2F"])=="drop", "the repeats themselves are held")
check(m.decide("Quarry Real",CHAT.pop(),["B7","9E","2F"])=="allow", "and the next thing they say gets through")
# ... and does it again with something else, twice: that does cost them their standing, but not their voice
for t in ("Has anyone got a spare bracket for a two inch pole, the old one rusted right through last winter","Heading over to the reservoir on Sunday to test the range, shout if you can hear me from there"):
    T[0]+=4000
    for i in range(6): say(m,g,"Quarry Real",t)
check(g.repeat_offender("Quarry Real") and not g.is_known("Quarry Real"), "different messages each count")
later(g,7*3600); mine=[m.decide("Quarry Real",CHAT.pop(),["B7","9E","2F"]) for _ in range(4)]
check(not outs(g) and mine==["allow"]*4, f"someone it knows is never timed out for repeating themselves ({mine})")
# the same from somebody new: timed out
m,g=make()
for t in ("Buy gravel here, the best price anywhere on this whole mesh tonight","Join the quarry club today and get free gravel for a whole year"):
    for i in range(6): say(m,g,"Quarry Pest",t)
check([b["value"] for b in outs(g)]==["Quarry Pest"] and m.decide("Quarry Pest",CHAT.pop(),["B7","9E","2F"])=="drop", f"a new name that keeps being stopped still is ({len(g.offences.get('Quarry Pest',()))})")

# another name with the same message goes with it, and again when the first one is stopped again
SAME="Quarry open day on the first, every load of gravel half price until noon"
m,g=make()
def pair():
    for n in ("Quarry Pest","Quarry Pal"): g.events.append(sg.Event(T[0]-5,["B7","9E"],n,SAME,"Public"))
    turn(g); return sorted(b["value"] for b in outs(g))
g.offences["Quarry Pest"]=[T[0]-60,T[0]-5]; one=pair(); later(g,g.TIMEOUT_SECONDS+3600); two=pair(); g.offences["Quarry Pest"].append(T[0]); three=pair()
check((one,two,three)==(["Quarry Pal","Quarry Pest"],[],["Quarry Pal","Quarry Pest"]), f"names that send the same message share one time-out, and the next ({one}, {two}, {three})")

# marked as spam: one time-out, on every channel, and not another when they speak again that day
def marked(**kw):
    m,g=make(**kw); say(m,g,"Quarry Two",CHAT.pop()); g.action("label",{"label":"spam","sender":"Quarry Two","text":"pasted from the other channel","channel":"Public","packet":"P1"}); turn(g); return m,g
m,g=marked(); first=outs(g)
check([b["value"] for b in first]==["Quarry Two"] and first[0]["expires"]-T[0]>5*3600, "a name you marked is timed out")
end=first[0]["expires"]; later(g,3600); say(m,g,"Quarry Two",CHAT.pop()); check(outs(g)[0]["expires"]==end, "speaking again doesn't make it longer")
later(g,end-T[0]+7200); check(not outs(g), "it ends by itself")
for i in range(3): say(m,g,"Quarry Two",CHAT.pop(),step=600)
check(not outs(g) and m.decide("Quarry Two",CHAT.pop(),["B7","9E","2F"])=="allow", "and they aren't timed out again for the same answer")
save_now=lambda g: g._save_state(force=True)
save_now(g); g2=sg.SpamGuard(dict(g.file_cfg)); check(g2.timeout_sets.get("Quarry Two")==[round(x,1) for x in g.timeout_sets["Quarry Two"]], "remembered through a restart")
def mark(g,n): e=[e for e in g.events if e.sender==n][-1]; g.action("label",{"label":"spam","sender":n,"text":e.text,"path":e.path,"channel":"Public","packet":e.packet}); turn(g)
mark(g,"Quarry Two"); check(len(outs(g))==1 and outs(g)[0]["expires"]-T[0]>5*3600, f"a new answer is a new reason ({outs(g)})")
# on another channel during it: what is left, no more
m,g=marked(); end=outs(g)[0]["expires"]; later(g,2*3600); ev=sg.Event(T[0]-5,["B7","9E"],"Quarry Two",CHAT.pop(),"#quarry"); g.events.append(ev); turn(g)
both={b["channel"]:b["expires"] for b in outs(g)}; check(set(both)=={"Public","#quarry"} and abs(both["#quarry"]-end)<5, f"another channel gets what is left of it ({ {k:round(v-end) for k,v in both.items()} })")
# someone it knew, marked: held where the message came in, once
m,g=make(known=60); say(m,g,"Quarry Real",CHAT.pop()); mark(g,"Quarry Real")
check([(b["kind"],b["value"]) for b in outs(g)]==[("imposter","B7")], f"your own answer still times out someone it knew ({[(b['kind'],b['value']) for b in outs(g)]})")
later(g,g.TIMEOUT_SECONDS+3600); say(m,g,"Quarry Real",CHAT.pop()); check(not outs(g), "and once is enough there too")
# held by something else through another repeater, later: no reason to time that way in out
m,g=make(known=60)
for t in ("Buy gravel here, the best price anywhere on this whole mesh tonight","Join the quarry club today and get free gravel for a whole year"):
    for i in range(6): say(m,g,"Quarry Real",t)
T[0]+=1800; ev=sg.Event(T[0]-5,["C4","9E"],"Quarry Real",CHAT.pop(),"Public"); ev.matched="newnames:Public"; g.events.append(ev); turn(g)
check(g.repeat_offender("Quarry Real") and not outs(g), "a hold that had nothing to do with it is never counted against a way in")
# the record of what has been timed out stays small
for i in range(50): g._timeout_why[f"N{i}"]=T[0]; g._timeout_left(f"N{i}",T[0])
T[0]+=3*86400; g._timeout_left("Last",T[0]); check(list(g.timeout_sets)==["Last"], "old ones are forgotten")
check(g._timeout_left("Last",T[0]-90000)==g.TIMEOUT_SECONDS, "a clock set back never makes one longer")
for i in range(700): g._offence(f"M{i}",T[0],LONG)
check(len(g._offence_said)==500, "and only so much is remembered about repeats")
check(not g.last_error, f"no errors ({g.last_error})"); time.time=REAL
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
