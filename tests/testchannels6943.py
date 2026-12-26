# Channels kept apart: a hold, an exception or a trusted name meant for one channel stays on that channel, in openHop's
# own rule engine and on the rules really written. Made-up channels, names and messages.
import copy, hashlib, itertools, json, logging, random, sys, time
from harness import *
logging.disable(logging.WARNING)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
def hk(n): return hashlib.sha256(n.encode()).digest()[:16].hex()
PUB=sg.PUBLIC_CHANNEL_KEY; by={}
for i in itertools.count():
    n=f"#quarry{i}"; by.setdefault(sg.channel_hash_byte(hk(n)),[]).append(n)
    if i>4000: break
P2,P3=by[sg.channel_hash_byte(PUB)][:2]                     # the same radio code as Public
rest=[v for k,v in sorted(by.items()) if k!=sg.channel_hash_byte(PUB)]
A,A2,A3=rest[0][:3]; B,B2=rest[1][:2]; LONE=rest[2][0]
KEY=lambda c: PUB if c=="Public" else hk(c)
T=time.time(); WAY=["9B","77"]; NEW="Quarry Newby"; REG="Quarry Reg"
class Pk:
    def __init__(s,who,text,path,key,bad=False):
        s.payload=bytearray(bytes.fromhex(enc(who,text,key))); s.transport_codes=[0,0]; s.p=path
        if bad: s.payload[1]^=0x55; s.payload[-1]^=0x33
    def get_path_hashes_hex(s): return s.p
    def get_payload_type(s): return 5
    def get_payload(s): return s.payload
def verdict(pe,who,text,path,ch,bad=False,hops=None):
    pe=json.loads(json.dumps(pe)); d=PolicyEngine(pe).evaluate(Pk(who,text,path,KEY(ch),bad),{"payload_type":5,"route_type":1,"hop_count":hops or len(path),"local_transmission":False})
    return d.action if d.action=="drop" else "pass"
def run(g,n=2):
    for _ in range(n): g.last_sync=0; g.sync_pending=True; g.poll_once()
def make(chans,watch=(),safe=(),objs=None,rules=(),**k):
    m=mock(); pe=m.policy["policy_engine"]; pe["objects"].update(copy.deepcopy(objs or {})); pe["rules"]+=list(rules)
    g=guard(m,**k); g.openhop_rulecheck_fix=lambda *a,**k: True; g.apply_settings({"mode":"protect"}); g.known[REG]=[T-60*86400,T-600,90]
    for c in chans: g.extra_channels[c]=hk(c)
    g.rebuild_cfg(); g.watch_channels|=set(watch); g.botsafe_channels|=set(safe); g.poll_once(); return m,g
def eng(m): return m.policy["policy_engine"]
def say(m,ch,who=NEW,text="hello there from the hill",path=WAY,**k): return verdict(eng(m),who,text,path,ch,**k)
def named(m,key): return [r["name"] for r in eng(m)["rules"] if key in json.dumps(r)]
def hop(g): g._add_block("hop:9B","hop","9B","x","hop",ttl=7200,from_ts=T); run(g)
def route(g): g._add_block("route:9B>77","route",["9B","77"],"x","hop-route",ttl=7200,from_ts=T); run(g)
def lock(g): g.action("lockdown",{"minutes":30}); run(g)

# 1. A channel that is only counted never changes what is held on a protected one, whatever kind of hold it is
for hold in (hop,route,lock):
    for mode in ("watch","safe"):
        m,g=make([P2],**{mode:[P2]}); hold(g); t=f"{hold.__name__}, {mode}"
        check(say(m,"Public")=="drop",f"{t}: held on Public")
        check(say(m,P2)=="pass",f"{t}: the other channel is left alone")
        check(say(m,"Public",who=REG)=="pass",f"{t}: someone known still gets through")
        check(not named(m,hk(P2)) and hk(P2) not in json.dumps(eng(m)["objects"]),f"{t}: nothing written names the other channel {named(m,hk(P2))}")
    m,g=make([LONE],watch=[LONE]); hold(g)
    check(say(m,"Public")=="drop" and say(m,LONE)=="pass",f"{hold.__name__}: an ordinary counted channel, as before")
    m,g=make([A,A2],watch=[A2]); hold(g)
    check(say(m,A)=="drop" and say(m,A2)=="pass",f"{hold.__name__}: the same between two channels that aren't Public")
    m,g=make([P2,P3,A,A2,A3,B,B2,LONE],watch=[P2,A2,LONE],safe=[P3,B2]); hold(g)
    got={c:say(m,c) for c in ("Public",P2,P3,A,A2,A3,B,B2,LONE)}
    want={c:"drop" if c in ("Public",A,A3,B) else "pass" for c in got}
    check(got==want,f"{hold.__name__}: many at once {[c for c in got if got[c]!=want[c]]}")
m,g=make([A,A2],watch=[A2],safe=[A]); g._add_block("links:Public","links",["quarry.example.test"],"x","links",ttl=7200,from_ts=T); run(g)
check(say(m,A,text="see quarry.example.test now")=="drop" and say(m,A2,text="see quarry.example.test now")=="pass","bot-safe keeps what it has next to a counted one")

m,g=make([LONE],safe=[LONE]); hop(g); check(say(m,"Public")=="drop" and say(m,LONE)=="pass","an automatic repeater hold leaves a bot-safe channel alone")
m,g=make([LONE],safe=[LONE]); g.action("block_hop",{"hop":"9B","match":"starts_known"}); run(g); check(say(m,LONE)=="drop","one of your own does not")

# 2. And the other way round: what is meant for Public stays off a counted channel
m,g=make([P2],watch=[P2],public_bots=True,public_bots_log_only=False,drop_damaged=True)
g.action("block_text",{"text":"cheap gravel from the quarry tonight","channel":"Public"}); run(g)
check(say(m,"Public",text="cheap gravel from the quarry tonight")=="drop" and say(m,P2,text="cheap gravel from the quarry tonight")=="pass","a text hold on Public only")
shape=next(r for r in sg.PUBLIC_BOT_SHAPES if r[0]=="starts_with")[1][0]+" quarry"
check(say(m,"Public",text=shape)=="drop" and say(m,P2,text=shape)=="pass","bots are kept off Public only")
check(say(m,P2)=="pass" and say(m,P2,hops=40)=="pass","its ordinary messages are never taken for damaged ones")
m,g=make([LONE],watch=[LONE],drop_damaged=True); check(say(m,"Public",bad=True)=="drop","damaged copies are still dropped when nothing is in the way")
m,g=make([P2],watch=[P2],floodguard=True); g.fg["limit"]=18; g.fg["guard_unread"]=time.time(); g.fg_can_act=lambda *a,**k: True; run(g)
check(say(m,P2,hops=20)=="pass","a counted channel isn't caught by a flood limit for messages that can't be read")
m,g=make([LONE],watch=[LONE],floodguard=True); g.fg["limit"]=18; g.fg["guard_unread"]=time.time(); g.fg_can_act=lambda *a,**k: True; run(g)
check(say(m,"Public",bad=True,hops=20)=="drop" and say(m,"Public",hops=20)=="pass","and that limit still works")

# 3. The order channels were added in makes no difference
seen=set(); names=[P2,P3,A,A2,A3,B,B2,LONE]
for seed in range(6):
    random.Random(seed).shuffle(names); m,g=make(names,watch=[P2,A2,LONE],safe=[P3,B2]); hop(g); g.trust_on={"Quarry T":{P2:T,A:T}}; run(g)
    seen.add(json.dumps([[r["name"],r["if"]] for r in eng(m)["rules"]],sort_keys=True))
check(len(seen)==1,f"the same rules in any order ({len(seen)})")

# 4. Changing a channel's protection, and a restart
m,g=make([P2]); hop(g)
for again in (False,True):
    for mode,twin in (("watch","pass"),("full","drop"),("botsafe","pass"),("watch","pass"),("full","drop")):
        g.action("channel_blocking",{"name":P2,"mode":mode,"confirm":True})
        if again: save_now(g); g=sg.SpamGuard(dict(g.file_cfg))
        run(g); check((say(m,"Public"),say(m,P2))==("drop",twin),f"{mode}{' after a restart' if again else ''}: {(say(m,'Public'),say(m,P2))}")
g.action("remove_channel",{"name":P2}); run(g); check(say(m,"Public")=="drop","removed")

# 5. A key you gave openHop yourself is never touched. openHop can then read that channel, so the protected one comes first
own=[{"channels":{"mine":hk(P2)}},{"channels":[{"name":"mine","secret":hk(P2)}]},{"channel_hash_groups":{"mine":[hk(P2)]}}]
for o in own:
    m,g=make([P2],watch=[P2],objs=o); hop(g)
    check(say(m,"Public")=="drop","held on Public with a key of your own")
    check(all(json.dumps(eng(m)["objects"].get(k))==json.dumps(v) if k=="channels" else eng(m)["objects"][k].get("mine")==v["mine"] for k,v in o.items()),"your key is still there")
    check(g.channel_notes().get(P2,"")!="","and the page says so")
rule={"id":7,"name":"mine too","enabled":True,"if":{"all":[{"field":"channel_hash","op":"equals","value":hk(P2)},{"field":"hop_count","op":"equals","value":88}]},"then":{"action":"drop"}}
m,g=make([P2],watch=[P2],rules=[rule]); hop(g)
check(say(m,"Public")=="drop" and rule in eng(m)["rules"],"the same when a rule of yours names it")

# 6. Trust on one channel
for w in ({},{"watch":[P2]}):
    m,g=make([P2],**w); g.trust_on={"Quarry T":{P2:T}}; hop(g)
    check(say(m,"Public",who="Quarry T")=="drop",f"trusted elsewhere isn't trusted on Public {w}")
    check(say(m,"Public",who=NEW)=="drop","nor is anyone else")
m,g=make([LONE]); g.trust_on={"Quarry T":{LONE:T,"Public":T}}; hop(g)
check(say(m,LONE,who="Quarry T")=="pass" and say(m,"Public",who="Quarry T")=="pass","where it was given it still counts")
m,g=make([A,A2]); g.trust_on={"Quarry T":{A:T}}; hop(g); check(say(m,A,who="Quarry T")=="pass","and keeps working next to another protected channel")

# 7. A hold of your own that can't work says so, instead of pretending
m,g=make([P2],safe=[P2])
for op,b in (("mute",{"sender":NEW}),("hold_name_hop",{"sender":NEW,"hop":"9B"}),("block_text",{"text":"cheap gravel from the quarry tonight"})):
    try: g.action(op,dict(b,channel=P2)); said=""
    except ValueError as ex: said=str(ex)
    check("same radio code" in said and "Public" in said,f"{op} explains itself: {said!r}")
check(not [k for k,b in g.blocks.items() if b.get("channel")==P2],"and nothing is left behind")
n=g.channel_notes(); check(P2 in n and "Public" in n[P2] and "Public" not in n and len(n[P2])<=240,f"the Channels page says it {n}")
m,g=make([A,A2]); n=g.channel_notes(); check(A in n and A2 in n[A] and A in n[A2],"two protected ones say they are treated alike")
m,g=make([LONE]); check(g.channel_notes()=={},"no note when nothing is shared")
check(g.status_now().get("channel_notes")=={} ,"it is in the page's data")

# 8. A channel only openHop has the key for isn't a new private channel
m,g=make([],objs={"channels":{"mine":hk(A)}},private_burst_hold=True); run(g); now=time.time()
for _ in range(g.PRIVATE_BURST_MIN+5): g.chan_events.append((now-10,sg.channel_hash_byte(hk(A)),"9B"))
check(not g.private_bursts(now),"known to openHop is known")
m,g=make([]); [g.chan_events.append((now-10,sg.channel_hash_byte(hk(A)),"9B")) for _ in range(g.PRIVATE_BURST_MIN+5)]
check(len(g.private_bursts(now))==1,"an unknown one is still noticed")

# 9. Every channel with the same code is named, not just one
m,g=make([A,A2,A3]); h=sg.channel_hash_byte(hk(A)); g.chan_heard[f"h:{h:02x}"]={"name":None,"hash":h,"first":T-90,"last":T,"days":{time.strftime("%Y-%m-%d"):[3,0,[]]}}
r=next(x for x in g.channels_heard(time.time()) if x["kind"]=="unnamed"); check(all(c in (r["shares"] or "") for c in (A,A2,A3)),f"all named: {r['shares']}")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
