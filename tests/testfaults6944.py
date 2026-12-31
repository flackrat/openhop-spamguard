# Four things put right in 6.94.4: a route hold leaves alone a route people use, a hold ends with the setting behind it,
# a slow check is not called a stopped one, and SpamGuard's records go by the list openHop was given.
# Made-up channels, names and messages.
import json, logging, sys, threading, time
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
def rules(m,key): return sum(key in str(r.get("name")) for r in m.policy["policy_engine"]["rules"])
TXT="Cheap gravel and free prizes at the quarry tonight"
NOISE=("P/M£<$£H","8KN_<%RV","I)*D6R<$",">8=2-A__","S</D_*_P","_HX4L<_:","Q,ZWX*%B","Z9QQ<K/A")
PEOPLE=("Quarry Ann","Quarry Bob","Quarry Cat")

# ---- 1. Route holds ----
def spam(m,g,n=6,tail=("2E","DF"),extra=("91",),start=0):
    for i in range(n): m.add(NOISE[(start+i)%len(NOISE)],f"{TXT} {start+i}",[("07","C4","66","A1")[i%4],*tail,*extra],ago=60-i*5)
    run(g)
def talk(m,g,who,path,text="morning all, clear up here"):
    m.add(who,text,list(path),ago=2); run(g,1)
def fresh(**k):
    OFF[0]=0; m=mock(); g=guard(m,floodguard=False,**k); g.apply_settings({"mode":"protect"}); g.poll_once(); return m,g
SAY=(("morning all from the ridge","is the mast still up","back later after lunch"),("anyone hear the relay today","my battery is flat again","off to walk the dog"),("lovely clear sky over here","signal seems weak just now","good chat that was"))
def people(m,g,path,who=PEOPLE,n=3):
    for i in range(n):
        for j,w in enumerate(who): talk(m,g,w,path,SAY[j][i])
        OFF[0]+=1300
KEY="stem:2E>DF"
stem=lambda g: KEY in g.blocks
m,g=fresh(); spam(m,g); check(stem(g) and m.decide("Quarry Newby","anyone about",["AB","2E","DF"])=="drop","a route only spam uses is still held")
for hours in (1,4,12,20):
    for restart in (False,True):
        m,g=fresh(); people(m,g,["9B","2E","DF"]); OFF[0]+=hours*3600
        if restart: g=again(g)
        spam(m,g); check(not stem(g) and m.decide("Quarry Newby","anyone about",["9B","2E","DF"])=="allow",f"three people used the route {hours} h before{', then a restart' if restart else ''}: not held")
m,g=fresh(); people(m,g,["9B","2E","DF"]); OFF[0]+=27*3600; spam(m,g); check(stem(g),"people last heard on it more than a day ago don't count")
for path in (["9B","DF","2E"],["2E","11","DF"],["9B","44","2E","51","DF"],["2E","44","DF"]):
    m,g=fresh(); people(m,g,path); OFF[0]+=3*3600; spam(m,g)
    check(not stem(g) and m.decide("Quarry Newby","anyone about",path)=="allow",f"people on {'>'.join(path)}, which the hold would match too: not held")
m,g=fresh(); people(m,g,["9B","2E","DF","11","12","13","14","15"]); OFF[0]+=3*3600; spam(m,g)
check(stem(g) and m.decide("Quarry Newby","anyone about",["9B","2E","DF","11","12","13","14","15"])=="allow","people on routes longer than the hold reaches: held, and they are not touched")
m,g=fresh(); people(m,g,["9B","2E","DF"],who=PEOPLE[:2]); OFF[0]+=3*3600; spam(m,g); check(stem(g),"two people are not enough to call it off")
m,g=fresh(); spam(m,g); spam(m,g,start=3); check(stem(g),"made-up names never count as people")
# an existing hold ends when people turn up on it, and stays away
m,g=fresh(); people(m,g,["9B","55"]); OFF[0]+=600; spam(m,g); check(stem(g),"held to begin with")
talk(m,g,PEOPLE[0],["9B","2E","DF"],SAY[0][2]); talk(m,g,PEOPLE[1],["AB","2E","DF"],SAY[1][2]); check(stem(g),"still held with two people on it")
talk(m,g,PEOPLE[2],["9B","2E","DF"],"evening all from the ridge"); run(g)
check(not stem(g) and rules(m,KEY)==0 and m.decide("Quarry Newby","anyone about",["9B","2E","DF"])=="allow","the third person ends it, and a newcomer gets through")
spam(m,g,n=8); check(not stem(g),"more spam that way doesn't bring it back"); h=again(g); spam(m,h,n=8); check(not stem(h),"nor after a restart")
m,g=fresh(); people(m,g,["9B","55"]); OFF[0]+=600; spam(m,g)
for j,w in enumerate(PEOPLE): talk(m,g,w,["9B","2E","DF"],SAY[j][1])
g=again(g); run(g); check(not stem(g),"nor does a restart just after they were heard")
m,g=fresh()
for i in range(3): g.action("allow_sender",{"sender":f"Quarry Friend {i}"}); talk(m,g,f"Quarry Friend {i}",["9B","2E","DF"],SAY[i][0])
OFF[0]+=7200; spam(m,g); check(not stem(g),"people you trust count as people")

m,g=fresh(); people(m,g,["9B","55"]); OFF[0]+=600; spam(m,g); g.action("extend",{"key":KEY,"seconds":3600})
for j,w in enumerate(PEOPLE): talk(m,g,w,["9B","2E","DF"],SAY[j][1])
run(g); check(stem(g),"one you chose to keep is never ended for you"); g.apply_settings({"enable_rotation_guard":False}); run(g); check(stem(g) and g.blocks[KEY]["source"]=="manual","nor by its setting")
# the first start after an update: the last way each person came in is already known, and damaged rows cost nothing
for bad in (None,[],{"9B>2E>DF":"x"},{"9B>2E>DF":{"Quarry Ann":"x"}}):
    m,g=fresh(); people(m,g,["9B","2E","DF"]); save_now(g); st=read_state(g.cfg["state_file"])
    if bad is None: st.pop("route_people")
    else: st["route_people"]=bad
    write_state(g.cfg["state_file"],st); OFF[0]+=4*3600; g=sg.SpamGuard(dict(g.file_cfg)); spam(m,g); check(stem(g)==isinstance(bad,dict),f"saved without it, or damaged: {str(bad)[:30]}")
# a channel's key changed in place, with nothing else about the list different
m,g=fresh(); g.extra_channels["#quarry"]="%032x"%77; g.rebuild_cfg(); c0=sg.channel_hash_byte("%032x"%77); g.watch_channels.add("#quarry"); run(g); g.shared_codes()
pub=sg.channel_hash_byte(sg.PUBLIC_CHANNEL_KEY); twin=next("%032x"%i for i in range(1,9000) if sg.channel_hash_byte("%032x"%i)==pub)
g.extra_channels["#quarry"]=twin; g.rebuild_cfg(); check("#quarry" in g.shared_codes()["out"],"a changed key is seen straight away"); g.extra_channels["#quarry"]="%032x"%77; g.rebuild_cfg(); check("#quarry" not in g.shared_codes()["out"],"and changed back")

# ---- 2. Switching a setting off ends the holds it made ----
QX="Quarry X"
H=[("enable_rotation_guard",KEY,"stem",["2E","DF"],"rotation",{}),("enable_rotation_guard","suffix:2E","suffix",["2E"],"rotation",{}),("enable_hop_rules","hop:9B","hop","9B","hop",{}),
 ("enable_hop_rules","route:9B>77","route",["9B","77"],"hop-route",{}),("hop_prefer_route","route:9B>66","route",["9B","66"],"hop-route",{"why":"8 brand-new names started on this route (narrower than blocking repeater 9B)"}),
 ("route_auto","route:9B>78","route",["9B","78"],"route-auto",{}),("route_surge","route:9B>79","route",["9B","79"],"route-auto",{"also":["route_auto"]}),
 ("enable_text_rules","text:a","text","quarry words here tonight","campaign",{}),("enable_text_rules","words:a","words",["quarry","gravel"],"campaign",{}),
 ("dedupe_enabled","text:b","text","quarry words copied tonight","dedupe",{}),("remember_sentences","sentence:a","text","quarry sentence kept tonight","campaign",{}),
 ("remember_sentences","sentencew:a","words",["quarry","sentence"],"campaign",{}),
 ("imposter_guard","imposter:a","imposter","9B","imposter",{"why":"A known name heard through the repeater spam is coming in by, which it has never used"}),
 ("name_budget","imposter:b","imposter","9B","imposter",{"why":"Their name sent 20 messages in ten minutes, all through a repeater they never use"}),
 ("name_budget","imposter:c","imposter","9B","budget",{}),("spoof_watch","imposter:d","imposter","9B","spoof",{"also":["imposter_guard"]}),("imposter_guard","imposter:e","imposter","9B","spoof",{"also":["spoof_watch"]}),
 ("signed_watch","imposter:f","imposter","9B","imposter",{"why":"Their name, without the signature of the key you trust as theirs, from a repeater they never use"}),
 ("slow_repeat","slowrepeat:a","repeat","quarry repeat all day","slowrepeat",{}),("slow_repeat","imposter:g","imposter","9B","slowrepeat",{}),("slow_repeat","persist:a","burst",QX,"slowrepeat",{}),
 ("repeat_guard","repeat:a","repeat","quarry repeat now","repeat",{}),("quick_resend","resend:a","repeat","quarry again","repeat",{"also":["quick_resend_hold","repeat_guard"]}),
 ("quick_resend_hold","resend:b","repeat","quarry again","repeat",{"also":["quick_resend","repeat_guard"]}),("replay_guard","replay:a","repeat","quarry old news","replay",{}),
 ("text_sense","sense:a","repeat","quarry sense","sense",{"set":{"text_sense_log_only":False}}),("auto_timeout","timeout:a","burst",QX,"timeout",{}),("name_budget","budget:a","burst",QX,"budget",{}),
 ("link_campaign","linkhost:quarry.example.test","links",["quarry.example.test/"],"linkhost",{}),("bot_broadcasts","pubbot:a","burst","Quarry Z","pubbot",{"why":"Posts the same message to Public and other channels, like a scheduled bot","on":"hold","off":"off"}),
 ("public_bots","pubbot:b","burst","Quarry Z","pubbot",{"why":"Sends the same text with one part changed, like a bot","set":{"public_bots_log_only":False}}),
 ("type_auto","ptype:0:7E","ptype",{"ptype":0,"hop":"7E"},"type-auto",{"also":["type_surge"]}),
 ("auto_lockdown","lockdown","lockdown",None,"auto-lockdown",{}),
 ("newname_flood_action","newnames:Public","newnames",None,"newname-flood",{"on":"hold","off":"off","only":"Public"}),("source_holds","airtime:4:7E","ptype",{"ptype":4,"hop":"7E"},"source-auto",{"on":"on","off":"off","set":{"floodguard":True}}),
 ("auto_senders","timer:a","burst",QX,"timer",{"on":"on","off":"off"}),("copied_lines","copy:a","repeat","quarry copied line","replay",{"on":"on","off":"off"}),("spam_ways","way:9B>76","route",["9B","76"],"spamway",{"on":"on","off":"off","only":"Public"})]
def make(st,x,**k):
    OFF[0]=0; m=mock(); g=guard(m,renew_holds=True,show_experimental=True,**k); g.apply_settings({"mode":"protect"}); g.apply_settings({st:x.get("on",True),**{a:True for a in x.get("also",())},**x.get("set",{})}); return m,g
def hold(g,key,kind,val,src,x,ttl=7200):
    T=time.time(); e={"who":QX} if kind in ("imposter","repeat") else {"only_channel":"Public"} if x.get("only") else None
    g._add_block(key,kind,val,x.get("why","x"),src,channel="Public",ttl=ttl,from_ts=T,extra=e); g.blocks[key].update(hits=3,last_hit=T,last_spam=T)
def old_state(g):   # as an earlier version saved it: nothing about which setting is behind a hold
    save_now(g); p=g.cfg["state_file"]; st=read_state(p)
    for b in st["blocks"].values(): b.pop("by",None)
    write_state(p,st); h=sg.SpamGuard(dict(g.file_cfg)); h.VERIFY_ADVERTS=False; return h
for st,key,kind,val,src,x in H:
    for how in ("plain","saved by an earlier version"):
        m,g=make(st,x); hold(g,key,kind,val,src,x); g.action("mute",{"sender":"Quarry Loud"}); mine=next(k for k,b in g.blocks.items() if b["source"]=="manual")
        g._add_block("hop:E1","hop","E1","x","hop" if st!="enable_hop_rules" else "rotation"); other="hop:E1"
        if how!="plain": g=old_state(g)
        run(g); there=key in g.blocks
        g.apply_settings({st:x.get("off",False)}); run(g)
        check(there and key not in g.blocks and rules(m,key)==0,f"{st} off ends {key} ({src}, {how}): was there {there}, still there {key in g.blocks}")
        check(mine in g.blocks and other in g.blocks,f"{st} off leaves your own hold and another setting's ({how})")
        OFF[0]+=7300; g.last_sync=0; run(g); check(key not in g.blocks,"and nothing renews it")
        h=again(g); run(h); check(key not in h.blocks and mine in h.blocks,f"{st}: nor does a restart bring it back")
m,g=make("enable_hop_rules",{}); hold(g,"hop:9B","hop","9B","hop",{}); g.action("extend",{"key":"hop:9B","permanent":True}); g=old_state(g); g.apply_settings({"enable_hop_rules":False}); run(g); check("hop:9B" in g.blocks,"one you kept for good in an earlier version stays")
# straight away, not at the next tidy-up
m,g=make("enable_rotation_guard",{}); hold(g,KEY,"stem",["2E","DF"],"rotation",{}); run(g); check(rules(m,KEY)>0,"in openHop"); g.apply_settings({"enable_rotation_guard":False}); check(rules(m,KEY)==0,"gone from openHop as soon as the setting is off")
# two settings behind one hold: it stays until both are off, and then lasts no longer than the one left asked for
W="quarry gravel offer tonight only"; tk=sg.text_key(W)
def both(first="campaign"):
    m,g=make("enable_text_rules",{"also":["dedupe_enabled"]}); T=time.time(); a=("campaign",6*86400,None); b=("dedupe",900,"Quarry First")
    for src,ttl,who in ((a,b) if first=="campaign" else (b,a)): g._add_block(tk,"text",W,f"from {src}",src,channel="Public",ttl=ttl,from_ts=T,sender=who)
    run(g); return m,g,T
for first in ("campaign","dedupe"):
    for off,left in (("enable_text_rules","dedupe_enabled"),("dedupe_enabled","enable_text_rules")):
        for restart in (False,True):
            m,g,T=both(first)
            if restart: g=again(g)
            g.apply_settings({off:False}); run(g); b=g.blocks.get(tk)
            check(bool(b) and m.decide("Quarry Other",W,["AB"])=="drop",f"{first} first, {off} off{', after a restart' if restart else ''}: the other setting's hold stays")
            if b: check((b["expires"]-T<=901)==(left=="dedupe_enabled"),f"and lasts as long as what is left asked for ({b['expires']-T:.0f} s)")
            if b and left=="dedupe_enabled": check(b["source"]=="dedupe","and is shown as that kind of hold")
            if restart: g=again(g)
            g.apply_settings({left:False}); run(g); check(tk not in g.blocks and m.decide("Quarry Other",W,["AB"])=="allow","both off: it ends")
for first in ("you","it"):
    m,g=make("enable_text_rules",{}); T=time.time()
    a=lambda: g.action("mark_spam",{"text":W,"sender":"Quarry Q","channel":"Public"}); b=lambda: g._add_block(tk,"text",W,"x","campaign",channel="Public",ttl=6*86400,from_ts=T)
    for f in ((a,b) if first=="you" else (b,a)): f()
    run(g); g.apply_settings({"enable_text_rules":False}); run(g); b_=next((b for b in g.blocks.values() if b["kind"]=="text"),None)
    check(bool(b_) and b_["source"]=="manual" and m.decide("Quarry Other",W,["AB"])=="drop",f"held by you as well ({first} first): stays, as yours"); g=again(g); run(g); check(any(b["kind"]=="text" for b in g.blocks.values()),"and after a restart")
# renewed only because of the renewing setting
m,g=make("renew_holds",{}); hold(g,"links:x","links",["quarry.example.test/"],"linkhost",{},ttl=60); g.blocks["links:x"].update(created=time.time()-90000); OFF[0]+=65; run(g)
check("links:x" in g.blocks and g.blocks["links:x"].get("renewed"),"renewed while the setting is on"); g.apply_settings({"renew_holds":False}); run(g); check("links:x" not in g.blocks,"let go when it is switched off")
m,g=make("renew_holds",{}); hold(g,"links:x","links",["quarry.example.test/"],"linkhost",{}); run(g); g.apply_settings({"renew_holds":False}); run(g); check("links:x" in g.blocks,"one that was never renewed keeps its own time")
# off and on again: only what is seen from then on counts
m,g=make("enable_rotation_guard",{}); hold(g,KEY,"stem",["2E","DF"],"rotation",{}); g.apply_settings({"enable_rotation_guard":False}); g.apply_settings({"enable_rotation_guard":True}); run(g); check(KEY not in g.blocks,"off and on again: the old hold isn't back")
# from real messages, and with the page and the checking loop at it at the same time
m,g=make("enable_text_rules",{"also":["dedupe_enabled"]})
for i,n in enumerate(NOISE[:5]): m.add(n,TXT+" come and see the gravel",["9B","77"],ago=50-i*5)
run(g); n=[k for k,b in g.blocks.items() if b["kind"] in ("text","words")]; check(len(n)>0,"held from real messages")
g.apply_settings({"enable_text_rules":False,"dedupe_enabled":False,"remember_sentences":False,"repeat_guard":False,"slow_repeat":False}); run(g); check(not [k for k,b in g.blocks.items() if b["kind"] in ("text","words")],f"and let go {list(g.blocks)}")
m,g=make("enable_rotation_guard",{}); err=[]
def busy(f):
    try:
        for i in range(25): f(i)
    except Exception as e: err.append(repr(e))
def page(i): g.apply_settings({"enable_rotation_guard":bool(i%2)})
def loop(i):
    with g.lock: hold(g,KEY,"stem",["2E","DF"],"rotation",{}) if g.cfg["enable_rotation_guard"] else None
    g.poll_once()
th=[threading.Thread(target=busy,args=(f,)) for f in (page,loop)]; [t.start() for t in th]; [t.join() for t in th]
g.apply_settings({"enable_rotation_guard":False}); run(g); check(not err and KEY not in g.blocks and rules(m,KEY)==0,f"switched while it was checking: ends off {err[:1]}")

# ---- 3. A slow check is not a stopped one ----
def said(g):
    h=g.health(); p=g.protection(h); c=next(x for x in p["parts"] if x["part"]=="check"); f=next(x for x in g.freshness() if x["part"]=="check")
    return " ".join(h["problems"]+h["warnings"]),c,p,f
OFF[0]=0; m=mock(); g=guard(m,floodguard=False); g.apply_settings({"mode":"protect"}); g.openhop_rulecheck_fix=lambda *a,**k: True
gate=threading.Event(); gate.set(); inside=threading.Event(); base=g._api
def slow(method,path,*a,**k):
    if not gate.is_set() and threading.current_thread().name=="loop": inside.set(); gate.wait(60)
    return base(method,path,*a,**k)
g._api=slow; stop=threading.Event(); lt=threading.Thread(target=g.run,args=(stop,),daemon=True,name="loop"); lt.start()
end=real()+20
while g.loop_beat is None and real()<end: time.sleep(.05)
t,c,p,f=said(g); check(c["state"]=="ok" and c["text"]=="Running" and "checking" not in t.lower(),f"running: {c}")
gate.clear(); inside.clear(); g.wake.set(); check(inside.wait(20),"a check is under way"); OFF[0]+=45
t,c,p,f=said(g); check("stopped" not in t and c["text"]=="Taking long" and c["state"]=="warn",f"45 seconds into a check: taking long, not stopped ({c['text']}, {t[:90]})")
check(p["state"]!="bad" and "taking" in t.lower(),f"what is in openHop still works, so it isn't called unprotected ({p['state']})")
OFF[0]+=400; t,c,p,f=said(g); check("stopped" in t and c["text"]=="Stopped" and p["state"]=="bad",f"seven minutes with nothing done is stopped ({c['text']})")
gate.set(); n=g.loop_count; end=real()+20
while g.loop_count<=n and real()<end: time.sleep(.05)
t,c,p,f=said(g); check(c["text"]=="Running" and c["state"]=="ok" and f["state"]=="ok","and running again once it finishes")
stop.set(); g.wake.set(); lt.join(20); OFF[0]+=45; t,c,p,f=said(g); check("stopped" in t and c["text"]=="Stopped","a loop that has ended is stopped, not slow")

# ---- 4. The records go by the list openHop was given ----
def flood_on(**k):
    OFF[0]=0; m=mock(); g=guard(m,floodguard=False,known_min_msgs=3,flood_recent_known=True,**k); g.apply_settings({"mode":"protect"}); T=time.time()
    for i in range(12): g.known[f"Quarry R{i}"]=[T-60*86400,T-600,90]
    g.known["Quarry Few"]=[T-9*86400,T-900,4]; run(g); return m,g
def heard(m,g,who,path,text="evening all, clear up here"):   # the message, with openHop's rules as they stood when it came
    act=m.decide(who,text,path); m.add(who,text,path); g.last_sync=time.time(); g.poll_once(); return act,g.events[-1].matched
for kind,add in (("a route",lambda g: g._add_block(KEY,"stem",["2E","DF"],"x","rotation",ttl=7200)),("a repeater",lambda g: g._add_block("hop:2E","hop","2E","x","hop",ttl=7200,match="contains_known")),("a lockdown",lambda g: g.action("lockdown",{"minutes":30}))):
    m,g=flood_on(); add(g); run(g); check(heard(m,g,"Quarry Few",["9B","2E","DF"])==("allow",None),f"{kind} held, no flood: someone known by a few messages passes, and it says so")
    m,g=flood_on(); add(g); g._add_block("newnames:Public","newnames",None,"x","newname-flood",channel="Public",ttl=1200,extra={"only_channel":"Public","via":["66"]}); run(g)
    a,s=heard(m,g,"Quarry Few",["9B","2E","DF"]); check((a=="drop")==bool(s) and a=="drop",f"{kind} held during a flood of new names: openHop {a}, SpamGuard says {s}")
    check(heard(m,g,"Quarry R1",["9B","2E","DF"])==("allow",None),"a regular passes, and it says so")
# the list changes a while before openHop hears of it, either way
m,g=flood_on(); g._add_block(KEY,"stem",["2E","DF"],"x","rotation",ttl=7200); run(g); g.known["Quarry New"]=[time.time()-9*86400,time.time()-60,9]
a,s=heard(m,g,"Quarry New",["9B","2E","DF"]); check((a=="drop")==bool(s) and a=="drop",f"known here but not yet in openHop: openHop {a}, SpamGuard says {s}")
run(g); a,s=heard(m,g,"Quarry New",["9B","2E","DF"],"and again later on"); check((a,s)==("allow",None),"once it is there: passes")
m.add("Quarry New","sent before the list had me",["9B","2E","DF"],ago=0); g.known["Quarry Newer"]=[time.time()-9*86400,time.time()-60,9]; time.sleep(1.2); g.last_sync=0; g.sync_pending=True; g.sync_policy(); g.last_sync=time.time(); g.poll_once(); check(g.events[-1].matched is None,"read after the list has changed again: judged by the one in force when it came")
m.add("Quarry Newest","I am not on the list yet",["9B","2E","DF"]); time.sleep(1.2); g.known["Quarry Newest"]=[time.time()-9*86400,time.time()-60,9]; g.sync_policy(force=True); g.last_sync=time.time(); g.poll_once(); check(bool(g.events[-1].matched),"and one that came before the list had them was held")
g.known.pop("Quarry New"); a,s=heard(m,g,"Quarry New",["9B","2E","DF"],"a third thing to say"); check((a=="drop")==bool(s),f"taken off here but still in openHop: openHop {a}, SpamGuard says {s}")
m,g=flood_on(); g._add_block(KEY,"stem",["2E","DF"],"x","rotation",ttl=7200); run(g); g=again(g); g.poll_once(); check(heard(m,g,"Quarry R1",["9B","2E","DF"])==("allow",None),"and right after a restart")
time.time=real
print(f"{ok} ok, {fail} failed"); print("ALL PASS" if not fail else "FAILED"); sys.exit(1 if fail else 0)
