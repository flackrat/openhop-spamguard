# Does openHop do what SpamGuard believes it does? Random histories of holds, answers, trust, channel changes, clock changes
# and restarts; after every step the rules in openHop are compared with the ones SpamGuard wants, and one message is put
# through openHop's own rule engine and through SpamGuard's own records. Made-up channels, names and messages.
# testengine6943.py [HISTORIES] [FIRST SEED]
import collections, hashlib, json, logging, os, random, sys, time
from harness import *
logging.disable(50)
real=time.time; OFF=[0.0]; time.time=lambda: real()+OFF[0]
N=int(sys.argv[1]) if len(sys.argv)>1 else 45; S0=int(sys.argv[2]) if len(sys.argv)>2 else 0
hk=lambda n: hashlib.sha256(n.encode()).digest()[:16].hex(); code=lambda n: sg.channel_hash_byte(sg.PUBLIC_CHANNEL_KEY if n=="Public" else hk(n))
names=[f"#quarry{i}" for i in range(3000)]; BASE=next(n for n in names if code(n)!=code("Public"))
TWIN=next(n for n in names if code(n)==code("Public")); TWIN2=next(n for n in names if n!=BASE and code(n)==code(BASE))
APART=[]
for n in names:
    if code(n) not in [code(x) for x in ["Public",BASE]+APART]: APART.append(n)
    if len(APART)==2: break
W="lantern antenna ridge quarry weather mast evening signal clear cable gate walk tonight relay battery".split()
P=["Quarry Ann","Quarry Bob","Quarry Newby","Quarry Dee",".......","Quarry É 🪨"]; HOPS=["C4","9B","E1","77","C4E1","9B00","FF"]
class Pk:
    def __init__(s,who,text,path,key): s.payload=bytearray(bytes.fromhex(enc(who,text,key))); s.transport_codes=[0,0]; s.p=path
    def get_path_hashes_hex(s): return s.p
    def get_payload_type(s): return 5
    def get_payload(s): return s.payload
def settle(g):
    for _ in range(2): g.last_sync=0; g.sync_pending=True; g.poll_once()
bad=collections.Counter(); ex={}; tot=collections.Counter()
def rec(k,info): bad[k]+=1; ex.setdefault(k,info)
def history(seed,shared):
    R=random.Random(seed); OFF[0]=0; m=mock(); CH=["Public",BASE]+([TWIN,TWIN2] if shared else APART); KEY={"Public":sg.PUBLIC_CHANNEL_KEY,**{c:hk(c) for c in CH[1:]}}
    g=guard(m,known_min_msgs=3,auto_timeout=R.random()<.5,renew_holds=R.random()<.5,drop_damaged=R.random()<.3,cross_channel_blocks=R.random()<.3); g.openhop_rulecheck_fix=lambda *a,**k: True
    g.apply_settings({"mode":"protect"}); g.extra_channels.update({c:KEY[c] for c in CH[1:]}); g.rebuild_cfg(); now=time.time()
    g.known["Quarry Ann"]=[now-60*86400,now-600,90]; g.known["Quarry Bob"]=[now-9*86400,now-600,12]
    for p in (["AA"],["AABB"]): m.add("Quarry Z",f"both lengths of code are in use {p}",p)
    settle(g); log=[]; line=" ".join(R.sample(W,8))
    def act(op,**b):
        try: g.action(op,b); log.append((op,b))
        except (ValueError,KeyError): pass
    for step in range(R.randrange(6,16)):
        x=R.random(); keys=list(g.blocks)
        if x<.45:
            hop=R.choice(HOPS); y=R.randrange(16); ch=R.choice(CH)
            if y==0: act("block_hop",hop=hop,**R.choice([{}, {"match":"contains"},{"match":"starts_known"},{"match":"contains_known"},{"channel":ch}]))
            elif y==1: act("block_route",route=">".join(R.choices([h for h in HOPS if len(h)==2],k=2)),**R.choice([{}, {"channel":ch}]))
            elif y==2: act("lockdown",minutes=R.choice([0,30]))
            elif y==3: act("mark_spam",sender=R.choice(P),text=line,channel=ch)
            elif y==4: act("mute",sender=R.choice(P),channel=ch)
            elif y==5: act("hold_name_hop",sender=R.choice(P),hop=hop[:2],channel=ch)
            elif y==6 and keys: act("unblock",key=R.choice(keys))
            elif y==7: act("allow_sender",sender=R.choice(P))
            elif y==8: act("watch",name=R.choice(P),on=R.random()<.6)
            elif y in (9,10): act("channel_blocking",name=R.choice(CH[1:]),mode=R.choice(["full","watch","botsafe"]),confirm=True)
            elif y==11 and keys: act("rule_action",key=R.choice(keys),action=R.choice([None,"drop","log_only"]))
            elif y==12: act("unallow_sender",sender=R.choice(P))
            elif y==13 and keys: act("block_channel",key=R.choice(keys),channel=R.choice(CH+[sg.ALL_CHANNELS]))
            elif y==14: g._add_block("hop:"+hop[:2],"hop",hop[:2],"x","hop",ttl=7200); log.append(("automatic hold",hop[:2]))
            elif y==15: g.trust_on.setdefault(R.choice(P[2:]),{})[ch]=time.time(); log.append(("trusted on",ch))
        elif x<.52: OFF[0]+=R.choice([300,3700,7300,80000,-600,-3700]); log.append(("clock",OFF[0]))
        elif x<.6: save_now(g); g=sg.SpamGuard(dict(g.file_cfg)); g.VERIFY_ADVERTS=False; g.openhop_rulecheck_fix=lambda *a,**k: True; log.append(("restart",))
        settle(g); rr=m.policy["policy_engine"]["rules"]; ours=[r for r in rr if g.is_our_rule(r)]; ids=[r["id"] for r in rr]
        with g.lock: want=g.build_rules()
        tot["rules compared"]+=1
        if json.dumps(ours,sort_keys=True)!=json.dumps(want,sort_keys=True): rec("the rules in openHop are not the ones wanted",(seed,log[-3:]))
        if len(set(ids))!=len(ids): rec("two rules share a number",(seed,log[-3:]))
        if not any(r["name"]=="my own rule" for r in rr): rec("your own rule was lost",(seed,log[-3:]))
        out={KEY[c] for c in g.shared_codes()["out"]} if hasattr(g,"shared_codes") else set()
        if any(k in json.dumps([ours,m.policy["policy_engine"]["objects"]]) for k in out): rec("a key that was left out came back",(seed,log[-3:]))
        ch=R.choice(CH); who=R.choice(P); long=R.random()<.2; path=R.choices(["C4E1","9B00","77AA"],k=2) if long else R.choices([h for h in HOPS if len(h)==2],k=R.randrange(1,4))
        text=line if R.random()<.35 else " ".join(R.sample(W,8)); pre=json.loads(json.dumps(g.blocks)); pe=json.loads(json.dumps(m.policy["policy_engine"])); t0=time.time()
        d=PolicyEngine(pe).evaluate(Pk(who,text,path,KEY[ch]),{"payload_type":5,"hop_count":len(path),"route_type":1,"local_transmission":False}); rn=next((r["name"] for r in pe["rules"] if r["id"]==d.rule_id),"-")
        m.add(who,text,path,key=KEY[ch])
        n=len(g.events); g.last_sync=time.time(); g.poll_once(); e=next((e for e in reversed(g.events) if e.packet==m.packets[-1]["packet_hash"]),None)
        if e is None: tot["not read (clock set back)"]+=1; continue
        tot["messages"]+=1; holds=[k for k,b in pre.items() if g.rule_action(b)=="drop" and b["created"]<=t0+1 and g.block_matches(b,e)]
        later=any(b["created"]>t0+1 for b in pre.values()); mode="counted" if ch in g.watch_channels else "bot-safe" if ch in g.botsafe_channels else "full"
        info=(seed,"shared" if shared else "apart",ascii(who),ch,mode,path,"SpamGuard:",holds,"openHop:",d.action,rn,log[-7:])
        if holds and d.action!="drop":
            # known and accepted: a hold learnt with short repeater codes, on a message that uses long ones
            if long and all(pre[k]["kind"] in ("hop","route","imposter") for k in holds): tot["long codes"]+=1; continue
            if "trusted-on" in rn and any(code(c)==code(ch) and c!=ch and who in g.trust_on and c in g.trust_on[who] for c in CH): tot["two protected channels, one code"]+=1; continue
            rec("SpamGuard says held, openHop lets it out: "+pre[holds[0]]["kind"],info)
        elif not holds and d.action=="drop":
            twin=[c for c in CH if c!=ch and code(c)==code(ch) and c not in g.watch_channels and c not in g.botsafe_channels]
            if later: tot["clock set back"]+=1; continue
            if any(z in rn for z in ("C4E1","9B00")): tot["long codes"]+=1; continue
            if twin and mode=="full": tot["two protected channels, one code"]+=1; continue   # can't be told apart
            rec("openHop stops it, SpamGuard shows nothing: "+rn.split(":")[1].split(" ")[0],info)
        else: tot["agree"]+=1
        if mode=="counted" and d.action=="drop": rec("something was stopped on a counted channel: "+rn.split(":")[1].split(" ")[0],info)
    m.srv.shutdown(); m.srv.server_close()
for i in range(N):
    for shared in (False,True): history(S0+i,shared)
print(dict(tot))
for k,v in bad.most_common(): print("FAIL",v,k,"\n     ",str(ex[k])[:1100])
print(f"{tot['agree']} passed, {sum(bad.values())} failed"); sys.exit(1 if bad else 0)
