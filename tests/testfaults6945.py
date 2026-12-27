# Put right in 6.94.5: holds that reached people who had nothing to do with the spam. Checked in openHop's own rule engine,
# on the rules as sent. Made-up channels, names, routes and messages.
import logging, sys, time
from harness import *
logging.disable(50)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
real=time.time; OFF=[0.0]; time.time=lambda: real()+OFF[0]
def run(g,n=2):
    for _ in range(n): g.last_sync=0; g.sync_pending=True; g.poll_once()
def again(g):
    save_now(g); h=sg.SpamGuard(dict(g.file_cfg)); h.VERIFY_ADVERTS=False; return h
def fresh(known=24,**k):
    OFF[0]=0; m=mock(); g=guard(m,**{"floodguard":False,"known_min_msgs":3,"known_min_minutes":30,**k}); g.apply_settings({"mode":"protect"}); T=time.time()
    for i in range(known): g.known[f"Quarry R{i}"]=[T-60*86400,T-600,90]
    g.poll_once(); return m,g
rules=lambda m,key: sum(key in str(r.get("name")) for r in m.policy["policy_engine"]["rules"])
ODD=["K7#Q2$XZ","9(PL<3VB","T%4WX&8J","B2+HH=6R","ZQ^1M;5T","5D>RR?0C","W3[NV]7K","X8:JQ!4P","6{GT}2SL","N0/YB~9F"]   # made up by a dice roll
random.seed(6945); NOISE=[rname() for _ in range(8)]   # names that count as made up on sight
SAY=["just got my new radio working","is this thing on at all","first message from the hill","hello from the top field","trying out a new aerial","anyone near the old mill",
     "good signal in the garden","what channel is busiest here","nice to find you all","testing from the shed roof","cold but bright this morning","who else is on today",
     "my battery lasted all night","kettle is on at last","that relay is a good one","off to walk the dog soon","can hear you loud and clear","back from the quarry now"]
WORDS=["granite","slate","marble","basalt","gravel","pebble","shingle","chalk","flint","clay"]
# ---- 1. A flood of new names is held where it comes in ----
def talkers(m):
    for i in range(4): m.add(f"Quarry R{i}",SAY[-1-i],["6E","2F"],ago=1500-i)
def flood(m,parts,ago=60):   # (how many, way in or None for a different one each time, made up?)
    n=0
    for count,way,odd in parts:
        for _ in range(count):
            m.add(ODD[n%len(ODD)] if odd else f"Quarry New{n}",f"{WORDS[n%10]} {WORDS[(n*3+1)%10]} {SAY[n%len(SAY)]}",[way or "%02X"%(0x20+n),"9D","E1","5C"],ago=ago+20*(20-n)); n+=1
NN="newnames:Public"; via=lambda g: (g.blocks.get(NN) or {"via":"no hold"}).get("via") or "whole channel"
late=lambda m,way,who="Quarry Later": m.decide(who,"anyone about this evening",[way,"9D","E1","5C"])
for made in range(0,8):
    m,g=fresh(enable_rotation_guard=False,enable_hop_rules=False); talkers(m); flood(m,[(made,"9B",True),(12,None,False)]); run(g); want=["9B"] if made>=4 else "whole channel"
    check(via(g)==want,f"{made} made-up names by one way in, 12 ordinary by others: {want}, got {via(g)}")
    check(late(m,"AB")==("allow" if made>=4 else "drop") and late(m,"9B")=="drop" and late(m,"9B","Quarry R9")=="allow",f"and openHop does just that ({made})")
for n,held in ((4,False),(5,True),(6,True)):   # 20 names in all: a quarter is 5
    m,g=fresh(enable_rotation_guard=False,enable_hop_rules=False); talkers(m); flood(m,[(8,"9B",True),(n,"45",False),(12-n,None,False)]); run(g); check((("45" in via(g)) if via(g)!="whole channel" else None)==held and late(m,"45")==("drop" if held else "allow"),f"another way in with {n} of 20 new names: {'held too' if held else 'left alone'}, got {via(g)}")
m,g=fresh(enable_rotation_guard=False,enable_hop_rules=False); talkers(m); flood(m,[(6,"9B",True),(12,"45",False)]); run(g); check(via(g)==["45","9B"] and late(m,"45")=="drop","made-up names by one way can't draw attention from a bigger flood by another")
m,g=fresh(enable_rotation_guard=False,enable_hop_rules=False); talkers(m); flood(m,[(10,None,True)]); run(g); check(via(g)=="whole channel" and late(m,"AB")=="drop","made-up names by ten ways in: the whole channel, as before")
m,g=fresh(enable_rotation_guard=False,enable_hop_rules=False); talkers(m); flood(m,[(6,"9B",True),(6,"45",True),(6,None,False)]); run(g); check(via(g)==["45","9B"],"a flood by two ways in: both")
m,g=fresh(enable_rotation_guard=False,enable_hop_rules=False); talkers(m); flood(m,[(3,"9B",True),(14,None,False)]); run(g); check(via(g)=="whole channel","wide to begin with")
for i in range(3): m.add(ODD[5+i],f"{WORDS[i]} {WORDS[i+4]} {SAY[i+3]}",["9B","9D","E1","5C"],ago=2-i*.5)
run(g); check(via(g)==["9B"] and late(m,"AB")=="allow",f"narrows as soon as there is enough to go by, and no wide rule is left ({via(g)})"); g=again(g); run(g); check(via(g)==["9B"] and late(m,"AB")=="allow" and late(m,"9B")=="drop","and after a restart")
m,g=fresh(enable_rotation_guard=False,enable_hop_rules=False); talkers(m); flood(m,[(4,"9B",True),(9,None,False)]); run(g); check(via(g)==["9B"],"narrow"); g.trust_on.setdefault(ODD[0],{})["Public"]=time.time(); run(g); check(via(g) in (["9B"],"whole channel"),"one of them trusted after all: worked out afresh")
# ---- 2, 3. Every route hold SpamGuard makes itself leaves alone a route people use ----
P=["Quarry Ann","Quarry Bob","Quarry Cat","Quarry Dan"]
def talk(m,g,who,path,k=0): m.add(who,SAY[(P.index(who)*4+k)%len(SAY)],list(path),ago=2); run(g,1)
def people(m,g,path,n):
    for k in range(4):
        for w in P[:n]: talk(m,g,w,path,k)
        OFF[0]+=1300
def surge(m,g,path,n=12):
    for i in range(n): m.add(f"Quarry Visitor{i:02d}{time.time()%1000:.0f}",f"{WORDS[i%10]} {SAY[(i+5)%len(SAY)]}",list(path),ago=300-i*20)
    run(g)
def odd(m,g,path,n=8):
    for i in range(n): m.add(NOISE[i%len(NOISE)],f"{WORDS[i%10]} {WORDS[(i*3+2)%10]} {SAY[(i+2)%len(SAY)]}",list(path),ago=100-i*8)
    run(g)
R="route:BA>AA"; W=["BA","AA","DE"]; new=lambda m,p=W: m.decide("Quarry Later","anyone about",p)
def kinds():
    yield "surge",dict(route_auto=True,enable_hop_rules=False,newname_flood_action="off"),(lambda m,g: None),surge
    yield "narrower than the repeater",dict(enable_hop_rules=True,hop_prefer_route=True,route_surge=False,newname_flood_action="off",enable_rotation_guard=False),(lambda m,g: None),surge
    yield "after you took a repeater's block off",dict(enable_hop_rules=True,route_surge=False,newname_flood_action="off",enable_rotation_guard=False),(lambda m,g: g.suppressed.__setitem__("hop:BA",time.time()+90000)),odd
for name,cfg,prep,spam in kinds():
    for n in (0,2,3,4):
        for restart in (False,True):
            m,g=fresh(**cfg); people(m,g,W,n); OFF[0]+=3*3600; prep(m,g)
            if restart: g=again(g)
            spam(m,g,W); held=n<3
            check((R in g.blocks)==held and new(m)==("drop" if held else "allow"),f"{name}: {n} people on it first{', restarted' if restart else ''}: {'held' if held else 'left alone'} ({R in g.blocks}, {new(m)})")
            check("hop:BA" not in g.blocks and new(m,["BA","77","DE"])=="allow",f"{name}: never the whole repeater instead ({n})")
    m,g=fresh(**cfg); people(m,g,W,3); OFF[0]+=26*3600; prep(m,g); spam(m,g,W); check(R in g.blocks,f"{name}: people last heard more than a day ago don't count")
    m,g=fresh(**cfg); people(m,g,["AA","BA","DE"],3); OFF[0]+=3*3600; prep(m,g); spam(m,g,W); check(R in g.blocks,f"{name}: people on the same repeaters the other way round aren't on this route")
    m,g=fresh(**cfg); people(m,g,["BA","AA"],3); OFF[0]+=3*3600; prep(m,g); spam(m,g,W); check(R not in g.blocks,f"{name}: people two repeaters away are, though")
    m,g=fresh(**cfg); people(m,g,["55","56","57"],4); prep(m,g); spam(m,g,W); check(R in g.blocks and rules(m,R)>0,f"{name}: held to begin with")
    talk(m,g,P[0],W); talk(m,g,P[1],W); check(R in g.blocks,f"{name}: two people turn up: stays")
    g.on_watch[P[3]]={"since":time.time(),"clean_from":time.time(),"need":7,"times":1,"why":"x","ok":0}; talk(m,g,P[3],W); check(R in g.blocks,f"{name}: someone on watch isn't counted")
    talk(m,g,P[2],W); run(g); check(R not in g.blocks and rules(m,R)==0 and new(m)=="allow",f"{name}: the third person ends it"); check("hop:BA" not in g.blocks,f"{name}: and nothing wider takes its place")
    spam(m,g,W); check(R not in g.blocks,f"{name}: more of the same doesn't bring it back"); g=again(g); run(g); check(R not in g.blocks and new(m)=="allow",f"{name}: nor a restart")
m,g=fresh(enable_hop_rules=True,route_surge=False,newname_flood_action="off",enable_rotation_guard=False); people(m,g,W,3); odd(m,g,W)
check("hop:BA" in g.blocks and new(m)=="drop","a repeater with signs of its own against it is still blocked, whoever uses that route")
m,g=fresh(enable_hop_rules=True,route_surge=False,newname_flood_action="off",enable_rotation_guard=False,known_min_msgs=1,known_min_minutes=0); surge(m,g,W); check(R in g.blocks,"the new names themselves never count as people, however easily a name becomes known")
# your own hold on the same route: left as it is, whichever ends first
for first in ("yours","its"):
    for restart in (False,True):
        m,g=fresh(route_auto=True); people(m,g,["55","56","57"],4); T=time.time(); mine=lambda: g.action("block_route",{"route":"BA>AA"}); its=lambda: g._add_block(R,"route",["BA","AA"],"x","route-auto",ttl=600,from_ts=time.time())
        (mine(),its()) if first=="yours" else (its(),mine()); by=dict(g.blocks[R]["by"]["you"]); run(g)
        for w in P[:3]: talk(m,g,w,W)
        if restart: g=again(g)
        OFF[0]+=700; run(g); b=g.blocks.get(R); check(bool(b) and new(m)=="drop" and b["by"]["you"]["until"]==by["until"] and b["by"]["you"]["reason"]==by["reason"],f"your hold ({first} first{', restarted' if restart else ''}) outlives the automatic one, its end and reason unchanged")
        g.apply_settings({"route_auto":False}); run(g); b=g.blocks.get(R); check(bool(b) and b["source"]=="manual" and abs(b["expires"]-by["until"])<2,"and stands alone as yours")
KIND=("route",) if "kind" in sg.SpamGuard.people_on.__code__.co_varnames else ()
# ---- 4. A time still to come never counts for longer ----
m,g=fresh(); people(m,g,W,3)
for w in P[:3]: g.known[w][0]-=86400
OFF[0]-=3000; T=time.time(); check(len(g.people_on(["BA","AA"],None,T,*KIND))==3 and all(t<=T for on in g.route_people.values() for t in on.values()),"clock set back: counted as now")
check(not g.people_on(["BA","AA"],None,T+86400+5,*KIND),"and no longer than a day from then")
m,g=fresh(); people(m,g,W,3); save_now(g); st=read_state(g.cfg["state_file"]); st["route_people"]={"BA>AA>DE":{P[0]:time.time()+3000,P[1]:time.time()+9e6,P[2]:time.time()-90000}}; write_state(g.cfg["state_file"],st); g=sg.SpamGuard(dict(g.file_cfg)); T=time.time()
got=g.route_people.get("BA>AA>DE",{}); check(set(got)=={P[0]} and got[P[0]]<=T,f"saved with odd times: an hour ahead is now, far ahead and long past are dropped ({got})")
# ---- 5, 6. Someone SpamGuard knows, somewhere new ----
def settled(who,**k):
    m,g=fresh(**{"newname_flood_action":"off","enable_hop_rules":False,"enable_rotation_guard":False,**k}); T=time.time(); g.known[who]=[T-60*86400,T-600,90]
    for i in range(18): m.add(who,f"{WORDS[i%10]} {WORDS[(i*7+3)%10]} talk {i}",["4C","2F"],ago=6500-i*300)
    run(g); return m,g
IMP=lambda g,way: any(b["kind"]=="imposter" and b["value"]==way for b in g.blocks.values())
def attack(m,g,way="9B"):
    for i in range(5): m.add(NOISE[i],"free gravel for everyone at the quarry tonight",[way,"77"],ago=40-i*5)
    run(g)
LOOK="Q\u0430rry S\u0430m"   # two look-alike letters in the name
m,g=settled(LOOK); attack(m,g); check(g.attack_on(),"spam is being stopped"); m.add(LOOK,"morning all from the far side",["0D","7C"],ago=1); run(g); e=g.events[-1]
check(e.obfuscated and g.is_known(LOOK),"the name does look disguised, and is known"); check(not IMP(g,"0D") and m.decide(LOOK,"still here",["0D","7C"])=="allow","known, disguised letters, a way in only they used: not held for their own messages")
g=again(g); run(g); m.add(LOOK,"and again after that",["0D","7C"],ago=1); run(g); check(not IMP(g,"0D"),"nor after a restart")
m,g=settled("Quarry Sam"); attack(m,g); m.add("Quarry Sam","look at my site everyone",["9B","77"],ago=1); run(g); check(IMP(g,"9B") and m.decide("Quarry Sam","more",["9B","77"])=="drop" and m.decide("Quarry Sam","more",["4C","2F"])=="allow","a known name by the way the spam comes in is still held there, and not from home")
m,g=settled("Quarry Sam",newname_flood_action="hold"); attack(m,g); g._add_block(NN,"newnames",None,"x","newname-flood",channel="Public",ttl=1200,extra={"only_channel":"Public","via":[]}); g.blocks[NN]["created"]-=60; run(g); m.add("Quarry Guest","hello from a newcomer",["0D","7C"],ago=3); run(g); check(g.events[-1].matched==NN,"a newcomer held with a flood of new names")
m.add("Quarry Sam","passing through here today",["0D","7C"],ago=1); run(g); check(not IMP(g,"0D"),"doesn't make that way in the spam's, so a regular by it is not held")
m,g=settled("Quarry Sam"); m.add("Quarry Pip","hello there everyone",["0D","7C"],ago=300); T=time.time()
LINK="a photo from the top https://photos.example.test/abc123"
check(not g.attack_on(),"nothing going on"); m.add("Quarry Sam",LINK,["5E","6F"],ago=1); run(g); check(not IMP(g,"5E") and m.decide("Quarry Sam","windy up here",["5E","AB"])=="allow","a link from somewhere new at a quiet time: not held")
m.add("Quarry Sam","q{`}w{`}\\e{`}r",["5F","6F"],ago=1); run(g); check(IMP(g,"5F"),"keyboard junk under a known name from somewhere new still is")
attack(m,g,"5E"); m.add("Quarry Sam","free gravel link here for all",["5E","6F"],ago=0); run(g); check(IMP(g,"5E"),"an attack starts: the check is on at once"); g=again(g); run(g); check(IMP(g,"5E"),"and after a restart")
OFF[0]+=2*3600; run(g); check(not g.attack_on() and not IMP(g,"5E"),"it is over: the hold has run out"); m.add("Quarry Sam",LINK+"4",["5E","6F"],ago=1); run(g); check(not IMP(g,"5E"),"and a link there is just a link again")
# ---- A lively conversation by someone it knows ----
QUICK=["morning","yes it is","about ten miles I think","not bad at all","the big aerial","just the one","on the shed","lol","two of them now","it bounced a bit","really","down by the quarry","after lunch maybe","new one next week",
       "same here","ha good one","off the roof","no idea why","blue one","it works again","kettle time","see you there","nearly dark","gone quiet now","all done"]
def chat(n,who="Quarry Sam",say=None,way="4C",homes=30,**k):
    m,g=fresh(**k)
    if homes: g.known[who]=[time.time()-60*86400,time.time()-600,90]; g.homes[who]={"4C":homes}
    for i in range(n): m.add(who,(say or QUICK.__getitem__)(i),[way,"2F"],ago=(n-i)*22)
    run(g); return m,g
stopped=lambda m,who="Quarry Sam",way="4C": m.decide(who,"one more thing",[way,"2F"])=="drop"
top=sg.SpamGuard(dict(chat(0)[1].file_cfg)).cfg["name_budget_max"]; check(top==14,f"the usual limit ({top})")
for n,held in ((14,False),(15,False),(17,False),(21,False),(22,True),(25,True)):
    m,g=chat(n); check(stopped(m)==held,f"{n} ordinary messages in ten minutes from someone it knows, by their usual repeater: {'held' if held else 'not held'}")
    if held: check(m.decide("Quarry Sam","one more thing",["77","2F"])=="allow","and still only by that repeater")
g=again(g); run(g); check(stopped(m),"and after a restart")
import string
blob=lambda size: (lambda i: "".join(random.choice(string.ascii_letters+string.digits) for _ in range(size)))
for what,say in (("long runs of letters and numbers",blob(60)),("links",lambda i: f"see https://quarry.example.test/{i}"),("app-packed text",lambda i: f"mct:{i}ab{i}"),("chat with one long run in it",lambda i: QUICK[i] if i!=9 else blob(40)(i))):
    m,g=chat(17,say=say); check(stopped(m),f"{what}: no extra room")
    m,g=chat(14,say=say); check(not any(b["source"]=="budget" for b in g.blocks.values()),f"{what}: the usual limit is as it was")
m,g=chat(17,who="Quarry Stranger",homes=0); check(stopped(m,"Quarry Stranger"),"a name it doesn't know: no extra room")
m,g=chat(17,way="9B"); check(stopped(m,way="9B") and not stopped(m),"a known name from somewhere that person never is: no extra room, and only held there")
m,g=chat(12,name_budget_max=8); check(not stopped(m),"it goes by your own limit: 12 at a limit of 8"); m,g=chat(13,name_budget_max=8); check(stopped(m),"and 13 is held")
m,g=chat(25,name_budget=False); check(not stopped(m),"switched off: nothing")
# ---- New Year ----
for t in ("All the best for 2027","Happy New Year 73","Happy New Year folks, 73","Best wishes for 2027 everyone"): check(sg.only_greeting(t),f"a greeting: {t}")
for t in ("73","2027","All the best prices for 2027","Best gravel 2027","Happy New Year 74","Happy New Year, vote gravel 73","The best of 2027 at quarry.example.test"): check(not sg.only_greeting(t),f"not only a greeting: {t}")
for t in ("All the best for 2027","Happy New Year folks, 73"):
    m,g=fresh(floodguard=False)
    for i in range(6): m.add(f"Quarry Guest{i}",t,["%02X"%(0x30+i*9),"2F"],ago=1500-i*200); run(g,1)
    run(g); check(not any(b["kind"] in("text","words") for b in g.blocks.values()) and m.decide("Quarry Later",t,["77","2F"])=="allow",f"six people say it: nobody is held ({t})")
# ---- Kept as it was: a failed write is never shown as protection ----
m,g=fresh(); g._add_block("hop:2E","hop","2E","x","hop",ttl=7200,match="contains_known"); run(g); base=g._api; g.known["Quarry Late"]=[time.time()-9*86400,time.time()-60,9]
def broken(method,path,*a,**k):
    if method=="POST" and path=="/api/policy": raise OSError("made up")
    return base(method,path,*a,**k)
def heard(text):
    act=m.decide("Quarry Late",text,["9B","2E"]); m.add("Quarry Late",text,["9B","2E"]); g.last_sync=time.time(); g.poll_once(); return act,bool(g.events[-1].matched)
g._api=broken; g.last_sync=0; g.sync_pending=True
try: g.poll_once()
except OSError: pass
check(g.sync_failed>0 and heard("hello from the ridge")==("drop",True),"known here, but openHop couldn't be told: shown as held, as it was"); g._api=base; run(g); time.sleep(1.1); check("Quarry Late" in m.policy["policy_engine"]["objects"]["spamguard"]["known_senders"] and heard("me again from the ridge")==("allow",False),"the next try works: passes, and says so")
g.loop_beat=time.time()-60; g.loop_began=time.time()-50; g.rules_confirmed=time.time()-9000; p=g.protection(g.health()); check(p["state"]!="ok" and next(x for x in p["parts"] if x["part"]=="check")["text"]=="Taking long" and next(x for x in p["parts"] if x["part"]=="rules")["state"]=="warn","a slow check with rules unconfirmed: both are shown, and never as all well")
time.time=real
print(f"{ok} ok, {fail} failed"); print("ALL PASS" if not fail else "FAILED"); sys.exit(1 if fail else 0)
