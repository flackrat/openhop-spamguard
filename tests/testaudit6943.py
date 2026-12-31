# What is saved comes back whole, your own holds work where you put them, a hold that only watches never stands in the way
# of one that stops, and the page says what openHop really did. Made-up channels, names and messages.
import json, logging, sys, time
from harness import *
logging.disable(logging.WARNING)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
T=time.time(); DAY=time.strftime("%Y-%m-%d"); NEW="Quarry Newby"; REG="Quarry Reg"
def make(**k):
    m=mock(); g=guard(m,**k); g.apply_settings({"mode":"protect"}); g.known[REG]=[T-60*86400,T-600,90]
    g.extra_channels["#quarry"]="%032x"%77; g.rebuild_cfg(); g.poll_once(); return m,g
def run(g,n=2):
    for _ in range(n): g.last_sync=0; g.sync_pending=True; g.poll_once()
def again(g): save_now(g); return sg.SpamGuard(dict(g.file_cfg))
row=lambda name,h,n: {"name":name,"hash":h&255,"first":T-9e5,"last":T-60,"days":{DAY:[n,1,[]]}}

# 1. Channel counts after a restart
def table(unnamed,named,first="unnamed"):
    a=[(f"h:{i:03x}",row(None,i,3+i)) for i in range(unnamed)]; b=[(f"n:#q{i}",row(f"#q{i}",i,40+i)) for i in range(named)]
    return dict(a+b if first=="unnamed" else b+a)
def back(t):
    m,g=make(); g.chan_heard=t; h=again(g); return h,h.chan_heard
for u,n in ((232,79),(0,400),(400,0),(150,30),(300,300),(700,20)):
    t=table(u,n); h,b=back(t); named=[k for k in t if t[k]["name"]]
    check(all(b.get(k)==t[k] for k in named),f"{u} unnamed, {n} named: every named one is back ({sum(k in b for k in named)} of {n})")
    keep=max(0,min(u,h.CHAN_HEARD_MAX-n)); got=[k for k in t if not t[k]["name"] and k in b]
    check(len(got)==keep and got==[k for k in t if not t[k]["name"] and k in set(sorted(got,key=lambda k:-t[k]["days"][DAY][0]))],f"{u} unnamed, {n} named: {len(got)} unnamed kept, {keep} fit")
    check(sorted(t[k]["days"][DAY][0] for k in got)==sorted((e["days"][DAY][0] for e in t.values() if not e["name"]),reverse=True)[:keep][::-1],"the busiest of them")
    said=[a["msg"] for a in h.activity if "unnamed channels" in a["msg"]]
    check(bool(said)==(keep<u),f"it says so when some had to go, and only then {said}")
t=table(5,5); t["n:#bad"]=dict(row(7,3,9)); t["n:#worse"]={"name":"#worse","hash":"x","days":{}}; t["zz"]="nonsense"; t["n:#q1"]=row("#q1",1,41)
h,b=back(t); check(all(k in b for k in ("h:000","n:#q4","n:#bad")) and b["n:#bad"]["name"]=="#bad" and "n:#worse" not in b and "zz" not in b,"damaged rows don't cost the good ones")
m,g=make(); g.watch_channels.add("#quarry")
g.auto_chan["#quarry"]={"state":"watch","found":T,"watched_s":g.AUTO_WATCH_S+1.0,"would":0,"seen_ts":T,"on_at":None,"waiting":"","why_off":""}
g.cfg["auto_protect_channels"]=True; g.settings["auto_protect_channels"]=True; g.auto_chan_base=set()
g.chan_heard=table(230,60); g.chan_heard["n:#quarry"]=row("#quarry",9,g.AUTO_MIN_MSGS+5); g.chan_who["#quarry"]={f"Quarry {i}":[T,1,T] for i in range(g.AUTO_MIN_NAMES+1)}
h=again(g); h.poll_once(); check("#quarry" not in h.watch_channels,"a channel that has been counted long enough is still switched on after a restart")

# 2. Every saved list comes back as long as it was, at the size it may grow to
Q=lambda i: f"Quarry {i}"
def fill(g,n):
    g.auto_chan={f"#q{i}":{"state":"watch","found":T,"watched_s":0.0,"would":0,"seen_ts":T,"on_at":None,"waiting":"","why_off":""} for i in range(n)}
    g.chan_new={f"#q{i}":{DAY:3} for i in range(n)}; g.chan_who={f"#q{i}":{"Quarry A":[T,1,T]} for i in range(n)}
    g.watch_channels={f"#q{i}" for i in range(n)}; g.allow_senders={Q(i) for i in range(n)}; g.on_watch={Q(i):{"since":T,"clean_from":T,"why":"x","due":T+9e5,"times":1} for i in range(n)}
    g.flood_repeats={f"k{i}":[T] for i in range(200)}; g.allow_texts={f"quarry words {i}" for i in range(n)}; g.suppressed={f"text:{i}":T+9e4 for i in range(n)}
    g.spam_marked={Q(i):[T] for i in range(n)}; g.offences={Q(i):[T,T] for i in range(n)}; g.mark_counts={Q(i):[1,0,T] for i in range(n)}; g.reviewed_names={Q(i):T for i in range(n)}
KEYS="auto_chan chan_new chan_who watch_channels allow_senders on_watch flood_repeats allow_texts suppressed spam_marked offences mark_counts reviewed_names".split()
m,g=make(); fill(g,450); was={k:len(getattr(g,k)) for k in KEYS}; h=again(g); now={k:len(getattr(h,k)) for k in KEYS}
check(was==now,f"nothing is shorter after a restart: { {k:(was[k],now[k]) for k in KEYS if was[k]!=now[k]} }")

# 3. Your own holds work on a bot-safe channel too
class Pk:
    def __init__(s,who,text,path,key): s.payload=bytearray(bytes.fromhex(enc(who,text,key))); s.transport_codes=[0,0]; s.p=path
    def get_path_hashes_hex(s): return s.p
    def get_payload_type(s): return 5
    def get_payload(s): return s.payload
def act(m,who,text="hello from the hill",path=("9B","77"),ch="#quarry"):
    pe=json.loads(json.dumps(m.policy["policy_engine"])); key="%032x"%77 if ch=="#quarry" else sg.PUBLIC_CHANNEL_KEY
    return PolicyEngine(pe).evaluate(Pk(who,text,list(path),key),{"payload_type":5,"route_type":1,"hop_count":len(path),"local_transmission":False}).action
def heard(m,g,who,text,path=("9B","77"),ch="#quarry",**v):
    m.add(who,text,list(path),key="%032x"%77 if ch=="#quarry" else sg.PUBLIC_CHANNEL_KEY); m.packets[-1].update(v); g.last_sync=time.time(); g.poll_once(); return g.events[-1]
for own in ({"op":"mute","sender":NEW},{"op":"hold_name_hop","sender":NEW,"hop":"9B"},{"op":"block_text","text":"cheap gravel from the quarry"},{"op":"block_hop","hop":"9B","match":"contains"},{"op":"block_route","route":"9B>77"}):
    for extra in ("","lockdown","flood"):
        m,g=make(floodguard=True); g.botsafe_channels.add("#quarry"); b=dict(own); op=b.pop("op"); g.action(op,dict(b,channel="#quarry"))
        if extra=="lockdown": g.action("lockdown",{"minutes":30})
        if extra=="flood": g.fg["limit"]=18; g.fg_can_act=lambda *a,**k: True
        run(g); says=heard(m,g,NEW,"cheap gravel from the quarry").matched
        check(act(m,NEW,"cheap gravel from the quarry")=="drop" and bool(says),f"your own {op} on a bot-safe channel {extra}")
m,g=make(); g.botsafe_channels.add("#quarry"); g._add_block("timeout:x","burst",NEW,"x","timeout",channel="#quarry",ttl=3600,from_ts=T); run(g)
check((act(m,NEW)=="drop")==bool(heard(m,g,NEW,"hello from the hill").matched),"for SpamGuard's own holds there, the page and openHop agree")

# 4. A hold that only watches never lets through what another one stops
def order(g,m):
    rr=[r["then"]["action"] for r in m.policy["policy_engine"]["rules"] if g.is_our_rule(r)]
    return "log_only" not in rr or "drop" not in rr[rr.index("log_only"):]
TXT="cheap gravel from the quarry tonight"
HOLDS=[("block_text",{"text":TXT,"channel":"#quarry"}),("mute",{"sender":NEW,"channel":"#quarry"}),("block_hop",{"hop":"9B","match":"contains"}),("block_hop",{"hop":"77","match":"contains_known"}),("block_route",{"route":"9B>77"}),("lockdown",{"minutes":30})]
import itertools
for a,b in itertools.permutations(range(len(HOLDS)),2):
    m,g=make(); g.action(*HOLDS[a]); ka=next(reversed(g.blocks)); g.action(*HOLDS[b])
    if len(g.blocks)<2: continue
    g.action("rule_action",{"key":ka,"action":"log_only"})
    for r in (0,1):
        if r: g=again(g)
        run(g); check(act(m,NEW,TXT)=="drop" and order(g,m),f"{HOLDS[a][0]} only watching, {HOLDS[b][0]} stopping{' after a restart' if r else ''}")
    e=heard(m,g,NEW,TXT); check(e.matched not in (None,ka),f"and it is put down to the one that stopped it ({e.matched})")
m,g=make(); [g.action(*x) for x in HOLDS]; keys=list(g.blocks)
for k in keys[:-1]: g.action("rule_action",{"key":k,"action":"log_only"})
run(g); check(act(m,NEW,TXT)=="drop","five watching, one stopping"); check(act(m,REG,"good evening all",path=("AB",))=="allow","someone known still gets through")
g.action("rule_action",{"key":keys[-1],"action":"log_only"}); run(g); check(act(m,NEW,TXT)!="drop","all six only watching: nothing is stopped")
m,g=make(floodguard=True); g.fg["limit"]=18; run(g); fl=[(r["name"].split(" ")[0],r["then"]["action"]) for r in m.policy["policy_engine"]["rules"] if "flood-" in r["name"]]
check(not g.fg_can_act() and [a for _,a in fl]==["drop","drop","drop","log_only"] and order(g,m),f"FloodGuard still learning: its basic limits come before the one that only counts {fl}")
mine={"id":3,"name":"my drop","enabled":True,"if":{"all":[{"field":"payload_type","op":"equals","value":5},{"field":"hop_count","op":"equals","value":2}]},"then":{"action":"drop"}}
m,g=make(); m.policy["policy_engine"]["rules"].append(mine); g.action("block_text",{"text":TXT,"channel":"#quarry"}); g.action("rule_action",{"key":next(iter(g.blocks)),"action":"log_only"}); run(g)
check(act(m,REG,TXT)=="drop" and mine in m.policy["policy_engine"]["rules"],"nor in the way of a rule of your own")

codes=["9B","FF","77","C4"]   # a route hold covers its own start and nothing else, whatever the codes are and however long they are written
for r in ([x,y] for x in codes for y in codes):
    m,g=make(); m.add(REG,"both lengths of code are in use",["AABB"]); m.add(REG,"a short one as well",["AA"]); run(g); g.action("block_route",{"route":">".join(r)}); run(g)
    cases=[[x,y] for x in codes for y in codes]+[[x,y,z] for x in codes for y in codes for z in ("00","FF")]+[[x+u,y+v] for x in codes for y in codes for u in ("00","FF") for v in ("00","FF")]+[[x] for x in codes]
    wrong=[p for p in cases if (act(m,NEW,path=p)=="drop")!=(p[:2]==r)]
    check(not wrong,f"route {'>'.join(r)}: only its own start {wrong[:3]}")

# 5. The Messages page goes by what openHop did
out=dict(transmitted=True,drop_reason=None); drop=dict(transmitted=False,drop_reason="Policy blocked: rule")
def shown(g,e): return next(r for r in g.quarantine({"status":"all","days":1,"group":False})["rows"] if r["packet"]==e.packet)
m,g=make(); g._add_block("hop:9B","hop","9B","x","hop",ttl=7200,from_ts=T-300); g.blocks["hop:9B"]["created"]=T-300; g.action("mute",{"sender":"Quarry Loud","channel":"#quarry"}); run(g)
a=heard(m,g,NEW,"good signal here by the river",ch="Public",**out); b=heard(m,g,"Quarry Two","lovely clear sky over town",ch="Public",**drop); c=heard(m,g,"Quarry Three","who else is on tonight then",ch="Public")
d=heard(m,g,"Quarry Loud","testing a brand new antenna",**out); f=heard(m,g,"Quarry Loud","my kettle has finally boiled",**drop); z=heard(m,g,".......","a new thing is out now, look",ch="Public",**out)
ra,rb,rc,rd,rf,rz=(shown(g,x) for x in (a,b,c,d,f,z))
check(all(x.matched for x in (a,b,c,d,f,z)),"all six had a hold")
check(ra["status"]=="genuine" and ra.get("result")=="out" and "went out" in ra["why"],f"held by SpamGuard, passed on by openHop: not shown as held {ra['status'],ra['why']}")
check(rd["status"]=="letthrough" and rz["status"]!="stopped" and rz.get("result")=="out","the same for spam: listed as missed")
check(rb["status"]=="held" and rf["status"]=="stopped" and rb.get("result")=="stopped","really stopped: as before")
check(rc["status"]=="held" and rc.get("result")=="unknown","openHop hasn't said: shown as not confirmed")
for md in ("monitor",):
    g.apply_settings({"mode":md}); run(g); e=heard(m,g,"Quarry Four","mast is back up after lunch",ch="Public",**out); r=shown(g,e); check(r["status"]=="held" and not r.get("result"),"while only watching nothing is claimed")
# and it says so by itself when a hold isn't being applied
m,g=make(); g._add_block("hop:9B","hop","9B","x","hop",ttl=7200,from_ts=T-300); g.blocks["hop:9B"]["created"]=T-300; run(g)
for i in range(3):
    e=heard(m,g,f"Quarry N{i}",f"hello from hill {i}",ch="Public",**out); g._count(e)
n=sum(h.get("l",0) for h in g.hist.values()); x=sum(h.get("x",0) for h in g.hist.values())
check(n>=3 and x==0,f"holds that weren't applied are counted, without calling the messages spam ({n}, {x})")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
