# Experimental: time-outs for spammers and their other names, and clear-cut held messages answered automatically.
# All names and messages are made up.
import sys, logging
from harness import *
logging.disable(logging.WARNING)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)

def E(name, text, ago=600):
    return sg.Event(time.time()-ago, ["A1","B2"], name, text, "Public")
SPAM="Quarry giveaway tonight, free gravel for everyone at the yard"
check(sg.DEFAULT_CONFIG["auto_timeout"] is False and sg.DEFAULT_CONFIG["auto_review"] is False, "both off by default")

m=mock(); g=guard(m, auto_timeout=True); g.apply_settings({"mode":"protect"}); g.poll_once()
g.spam_marked["Quarry Spam"]=[time.time()-600]
for n in ("Quarry Spam","Quarry Alt1","Quarry Alt2"): g.events.append(E(n, SPAM))
g.events.append(E("Quarry Ann", "good morning all")); g.events.append(E("Quarry Spam", "good morning all"))   # greetings never tie names together
g.events.append(E("Quarry Bob", "morning all, anyone at the quarry later?"))
cand=g.timeout_candidates(time.time())
check(set(cand)=={"Quarry Spam","Quarry Alt1","Quarry Alt2"}, "the marked name and new names with the same message are picked")
check("same message" in cand["Quarry Alt1"][1], "the reason says why")
g.last_sync=0; g.sync_pending=True; g.poll_once()
held={b["value"] for b in g.blocks.values() if b.get("source")=="timeout"}
check(held=={"Quarry Spam","Quarry Alt1","Quarry Alt2"}, "they are timed out")
check(all(b["expires"]-time.time()<=g.TIMEOUT_SECONDS+5 for b in g.blocks.values() if b.get("source")=="timeout"), "time-outs end by themselves")
# known people are never timed out
g2=guard(mock(), auto_timeout=True); g2.poll_once()
g2.spam_marked["Quarry Spam"]=[time.time()-600]
g2.events.append(E("Quarry Spam", SPAM)); g2.events.append(E("Quarry Known", SPAM))
g2.allow_senders.add("Quarry Known") if isinstance(g2.allow_senders,set) else g2.allow_senders.update({"Quarry Known":1})
check("Quarry Known" not in g2.timeout_candidates(time.time()), "a name on your allow list is never timed out")
# off
g3=guard(mock()); g3.apply_settings({"mode":"protect"}); g3.poll_once()
g3.spam_marked["Quarry Spam"]=[time.time()-600]; g3.events.append(E("Quarry Spam", SPAM)); g3.poll_once()
check(not any(b.get("source")=="timeout" for b in g3.blocks.values()), "nothing is timed out with the setting off")

# someone it knew: a time-out never holds the name everywhere, only the way the trouble came in, because a name isn't proof of
# who sent it (6.95.0)
def knew(home=None, way="A1", known=40, hold=None, mark=True, name="Quarry Real"):
    m=mock(); g=guard(m, auto_timeout=True, known_min_msgs=3, known_min_minutes=60); g.apply_settings({"mode":"protect"}); g.poll_once(); now=time.time()
    if known: g.known[name]=[now-20*86400, now-3600, known]
    if home: g.homes[name]={home:40}
    if mark: g.spam_marked[name]=[now-600]; g.labels[f"{name}|{SPAM}"]="spam"
    g.on_watch[name]={"since":now-600,"clean_from":now-600,"times":1,"ok":0,"why":"marked"}
    for n in (name,"Quarry Alt1"): g.events.append(sg.Event(now-600,[way,"2F"],n,SPAM,"Public"))
    if hold: g.blocks["imposter:x"]={"id":9901,"kind":"imposter","value":hold,"who":name,"source":"manual","reason":"","created":now-900,"expires":now+86400,"hits":0,"channel":"Public","manual":True}
    turn(g); return m,g
def turn(g): g.last_sync=0; g.sync_pending=True; g.poll_once()
def says(m,way,who="Quarry Real",text="Back home now, kettle on"): return m.decide(who,text,[way,"2F"])
TO=lambda g: sorted((b["kind"],b["value"]) for b in g.blocks.values() if b.get("source")=="timeout")
m,g=knew(home="B7"); check(TO(g)==[("burst","Quarry Alt1"),("imposter","A1")], f"the other name is held, and this one only through the repeater the trouble came in by ({TO(g)})")
check(says(m,"B7")=="allow" and says(m,"A1")=="drop" and says(m,"A1",text="Gravel again tomorrow, pass it on")=="drop", "the person gets through their own repeater, and whoever used their name does not, whatever they say next")
check("only messages that come in this way are held" in next(b["reason"] for b in g.blocks.values() if b.get("source")=="timeout" and b["kind"]=="imposter"), "and the reason says so")
m,g=knew(home="B7",hold="C4"); check(("imposter","A1") in TO(g) and says(m,"B7")=="allow" and says(m,"C4")=="drop" and says(m,"A1")=="drop", "a copier already held one way gets no shelter from it: a second way in is held too")
m,g=knew(home="A1"); check(("imposter","A1") in TO(g) and says(m,"A1")=="drop" and says(m,"55")=="allow", "trouble that came in by their own repeater, with no sign of a copier: held there")
m,g=knew(home="A1",hold="C4"); check(("imposter","A1") not in TO(g) and says(m,"A1")=="allow", "the same while someone is copying them: their own repeater is left alone")
m,g=knew(home="B7",known=0); check(("burst","Quarry Real") in TO(g), "a name it never knew is held everywhere, as before")
m,g=knew(home="A1"); g._copied_names=lambda now,within=None: {"Quarry Real"} if (within or 7*86400)>3*86400 else set()
check(not g._copied_person("Quarry Real") and g._timeout_ways("Quarry Real",time.time())==["A1"], "a copy seen days ago no longer counts: a time-out goes by the last day")
# it lasts through a restart, ends by itself, ends on Not spam, and a hold on the whole name from before gives way to it
m,g=knew(home="B7"); save_now(g); g2=sg.SpamGuard(dict(g.file_cfg)); g2.VERIFY_ADVERTS=False; turn(g2)
check(("imposter","A1") in TO(g2) and says(m,"B7")=="allow" and says(m,"A1")=="drop", f"after a restart it is the same ({TO(g2)})")
k=next(k for k,b in g2.blocks.items() if b.get("source")=="timeout" and b["kind"]=="imposter"); check(0<g2.blocks[k]["expires"]-time.time()<=g2.TIMEOUT_SECONDS+5, "it ends by itself")
g2.spam_marked.clear(); g2.labels.clear(); g2.blocks[k]["expires"]=time.time()-1; turn(g2); check(k not in g2.blocks and says(m,"A1",text="Kettle on again")=="allow", "and once it has, nothing of it is left")
m,g=knew(home="B7"); g.allow_senders.add("Quarry Real"); turn(g); check(("imposter","A1") not in TO(g), "trusting them ends it")
m,g=knew(home="B7"); g.blocks={k:b for k,b in g.blocks.items() if b.get("source")!="timeout"}
g._add_block(g._timeout_key("Quarry Real","Public"),"burst","Quarry Real","You marked this name as spam, or it kept being stopped","timeout",channel="Public",ttl=3600); turn(g)
check(TO(g)==[("burst","Quarry Alt1"),("imposter","A1")] and any("holds only the way the trouble came in" in str(a) for a in g.activity), "one on the whole name, set by an earlier version, gives way to it and says why")
# slow repeats: what someone else sends under the name doesn't cost the person their standing
REAL=time.time; T=[REAL()]
def slow(way, home="B7"):
    time.time=lambda: T[0]
    m=mock(); g=guard(m, known_min_msgs=3, known_min_minutes=60); g.apply_settings({"mode":"protect"}); g.poll_once(); now=time.time()
    g.known["Quarry Real"]=[now-20*86400, now-3600, 60]; g.homes["Quarry Real"]={home:40}
    for text in ("Buy gravel here, the best price anywhere on this whole mesh","Join the quarry club today and get free gravel for a year"):
        for i in range(5): m.add("Quarry Real", text, [way,"9E","2F"]); turn(g); T[0]+=2400; turn(g)
    return m,g
m,g=slow("F0"); check(any(b.get("source")=="slowrepeat" for b in g.blocks.values()), "the repeats are held")
check(g.is_known("Quarry Real") and not g.offences.get("Quarry Real"), "but someone else's, from elsewhere, don't count against the person")
check(m.decide("Quarry Real","Join the quarry club today and get free gravel for a year",["F0","9E","2F"])=="drop", "and those copies are still held")
m,g=slow("B7"); check(g.offences.get("Quarry Real") and not g.is_known("Quarry Real"), "the person's own, from their own repeater, still do")
# someone who chats under the name first, so their way in looks like the person's own, then spams (6.95.0)
WORDS=[f"{x} {y} {z}" for x in ("My neighbour","The old bridge","Our cat","The ferry","My bike","The market") for y in ("got lost","needs fixing","made me laugh","went well") for z in ("last night","after lunch","in the rain")]
def usurp(ways=("F0",), days=20, on=True, chat=8, rounds=1):
    time.time=lambda: T[0]; random.seed(4); words=random.sample(WORDS,len(WORDS)); random.seed()
    m=mock(); g=guard(m, auto_timeout=on, known_min_msgs=3, known_min_minutes=60); g.apply_settings({"mode":"protect"}); g.poll_once(); now=T[0]; n="Quarry Real"
    def say(t,way,step): m.add(n,t,[way,"9E","2F"]); turn(g); T[0]+=step; turn(g)
    if days: g.known[n]=[now-days*86400, now-3600, 60]; g.homes[n]={"B7":40}
    else:
        for i in range(10): say(words.pop(),"B7",600)
    for i in range(chat): say(words.pop(),ways[i%len(ways)],600)
    seen=[]
    for r in range(rounds):
        for text in ("Buy gravel here, the best price anywhere on this whole mesh","Join the quarry club today and get free gravel for a year"):
            for i in range(6): say(text+(f" part {r}" if r else ""),ways[i%len(ways)],900)
        seen.append(sorted((b["kind"],b["value"]) for b in g.blocks.values() if b.get("source")=="timeout"))
        own=[m.decide(n,words.pop(),["B7","9E","2F"]) for _ in range(3)]; check(own==["allow"]*3, f"{len(ways)} ways in, known {days or 'only today'}, round {r+1}: the person coming back gets through ({own}, {seen[-1]})")
        T[0]+=g.TIMEOUT_SECONDS+3600; turn(g)
        check(not any(b.get("source")=="timeout" and b["expires"]<T[0] for b in g.blocks.values()), "and what was set has ended by itself")
    return m,g,seen
for days in (20,0):
    m,g,_=usurp(days=days,on=False); check(g.is_known("Quarry Real") and not g.offences.get("Quarry Real"), f"known {days or 'only today'}: chatting there first doesn't make it the person's own way in, so the spam doesn't cost them their standing")
    for ways in (("F0",),("F0","E1","D2")):
        m,g,seen=usurp(ways,days,rounds=2); check(not any(v=="B7" or k=="burst" for r in seen for k,v in r), f"{len(ways)} ways in, known {days or 'only today'}: never the person's own repeater, never the whole name ({seen})")
check(g.new_ways.get("Quarry Real") is None or "B7" not in g.new_ways["Quarry Real"], "their first way in is never taken for a new one")
def quick(n, way):   # a person who began using a second repeater today, in a quick back and forth of ordinary words
    m=mock(); g=guard(m, known_min_msgs=3, known_min_minutes=60, vary_limits=False); g.apply_settings({"mode":"protect"}); now=T[0]
    g.known["Quarry Real"]=[now-20*86400, now-3600, 60]; g.homes["Quarry Real"]={"B7":40,way:9}; g.new_ways["Quarry Real"]={way:now-7200} if way!="B7" else {}
    for i,t in enumerate(random.sample(WORDS,n)): m.add("Quarry Real", t, [way,"2F"], ago=(n-i)*25)
    turn(g); turn(g); return [b for b in g.blocks.values() if b.get("who")=="Quarry Real" or b.get("value")=="Quarry Real"]
room=int(guard(mock(), vary_limits=False).cfg["name_budget_max"])
check(not quick(room+2,"B7") and not quick(room+2,"F0"), "has as much room there as through the first one")
m,g,_=usurp(on=False); save_now(g); g2=sg.SpamGuard(dict(g.file_cfg)); check(g._new_way("Quarry Real","F0") and g2._new_way("Quarry Real","F0") and not g2._new_way("Quarry Real","B7"), "remembered through a restart")
T[0]+=90000; check(not g2._new_way("Quarry Real","F0"), "after a day it counts like any other: people do move")
save_now(g2); check(not sg.SpamGuard(dict(g.file_cfg)).new_ways, "and nothing more is kept about it")
g=guard(mock())
for i in range(2500):
    g.homes[f"N{i}"]={"A1":9}; g._note_new_way(type("E",(),{"sender":f"N{i}","path":["B2"],"first_hop":"B2","ts":time.time()})(),{})
for i in range(40): g._note_new_way(type("E",(),{"sender":"N2499","path":["B2"],"first_hop":f"{i:02X}","ts":time.time()})(),{})
check(len(g.new_ways)==2000 and len(g.new_ways["N2499"])==8, "only so much is ever remembered")
time.time=REAL

# auto review
g4=guard(mock(), auto_review=True)
ag=g4._q_agrees_fn([{"sender":f"Quarry N{i}","text":SPAM} for i in range(3)]+[{"sender":"Quarry Solo","text":"a single odd message here"}])
check(ag({"sender":"Quarry N1","text":SPAM}), "the same message from three new names is clear-cut")
check(not ag({"sender":"Quarry Solo","text":"a single odd message here"}), "a lone new name still asks for an answer")
g4.spam_marked["Quarry Spam"]=[time.time()-600]; ag=g4._q_agrees_fn([])
check(ag({"sender":"Quarry Spam","text":"anything"}), "a name marked as spam today is clear-cut")
for x in (g,): check(x.last_error in (None,""), f"no errors ({x.last_error})") if hasattr(x,"last_error") else None
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
