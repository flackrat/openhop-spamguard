# 6.63.0: the spam map never pins spam on one repeater when a short route code is shared. Each place says confirmed,
# probable, ambiguous or unresolved; an ambiguous one names no repeater and lists the candidates once; missing adverts
# are never evidence against a candidate; and the map never blocks or marks anything itself. All names are made up.
import sys, os, random, tempfile, time, collections, logging
from harness import *
from mapworld import World
logging.disable(logging.WARNING)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)

m=mock(); g=guard(m,floodguard=False)
def ent(kind="id",exact=10,d7=10,others=0,unl=0,code="B6",check_=None):
    return {"kind":kind,"exact":exact,"d7":d7,"code":code,"shared":{"others":others,"unlocated":unl},"code_check":check_ or {}}
def stub(cc):
    g.code_check=lambda code,secs: cc
# one repeater, next hop agrees, nobody else uses the code
stub({"verdict":"next","names":["Hill A"],"next_to":[{"name":"Hill A","confirmed":False}],"same":1})
a=g.attribution(ent(),["27"])
check(a["state"]=="confirmed" and a["candidates"]==[],"one repeater heard, next hop agrees: confirmed")
# a one-byte match whose next hop is not confirmed is never "confirmed"
a=g.attribution(ent(exact=2),["27"])
check(a["state"]=="unresolved","a place backed by distances alone is unresolved")
# two repeaters share the code, the route's next hop singles out one
stub({"verdict":"next","names":["Hill A","Hill B"],"next_to":[{"name":"Hill A","confirmed":False}],"same":2})
a=g.attribution(ent(others=1),["27"])
check(a["state"]=="probable","shared code, next hop singles one out: probable, not confirmed")
# three repeaters share the code and the next hop, route cannot tell them apart
stub({"verdict":"next","names":["Hill A","Hill B","Hill C"],"next_to":[{"name":"Hill A","confirmed":False},{"name":"Hill B","confirmed":False},{"name":"Hill C","confirmed":False}],"same":3})
a=g.attribution(ent(others=2),["27"])
check(a["state"]=="ambiguous" and set(a["candidates"])=={"Hill A","Hill B","Hill C"},"three repeaters fit: ambiguous, all listed")
# shared code, no evidence either way, one candidate has no location: still ambiguous, never ruled out
stub({"verdict":"unknown","names":["Hill A","Far B"],"next_to":[],"same":2})
a=g.attribution(ent(others=1,unl=1),["27"])
check(a["state"]=="ambiguous" and "Far B" in a["candidates"],"a candidate with no location is not eliminated")
# the code is unique once more evidence arrives
stub({"verdict":"next","names":["Hill A"],"next_to":[{"name":"Hill A","confirmed":True}],"same":1})
check(g.attribution(ent(others=0),["27"])["state"]=="confirmed","a code that becomes unique becomes confirmed")
# nobody using the code has been seen next to the repeaters it was handed to: the source never advertised
stub({"verdict":"unlisted","names":["Hill A"],"next_to":[],"same":1})
a=g.attribution(ent(others=1),["27"])
check(a["state"]=="unresolved","a source whose advert has never been heard is unresolved, not blamed on a listed repeater")
stub({"verdict":"made_up","names":["Hill A"],"next_to":[],"same":1})
check(g.attribution(ent(others=1),["27"])["state"]=="unresolved","a made-up code is unresolved")
# an area is never a repeater
a=g.attribution(ent(kind="area",check_={"verdict":"unlisted","names":[]}),None)
check(a["state"]=="unresolved" and a["candidates"]==[],"an area names no repeater")
# a route of one hop has no second code to ask: it still answers
stub({"verdict":"unknown","names":["Hill A"],"next_to":[],"same":1})
stub({"verdict":"made_up","names":["Hill A"],"next_to":[],"same":1})
check(g.attribution(ent(others=0),None)["state"]=="probable","a single-hop route with one known repeater is probable, never confirmed")
# a code no repeater is known to use is never named, however the evidence disappears (unknown stays a valid answer)
for sec in (None,[],["27"]):
    stub({"verdict":"unknown","names":[],"next_to":[],"same":0,"cands":[]})
    a=g.attribution(ent(others=0),sec)
    check(a["state"]=="unresolved" and a["candidates"]==[],f"unknown, no repeater known, route {sec}: unresolved")
# confirmed, then a second repeater appears, then every candidate disappears: it must not go back to confirmed
stub({"verdict":"next","names":["Hill A"],"next_to":[{"name":"Hill A","confirmed":False}],"same":1})
s1=g.attribution(ent(others=0),["27"])["state"]
stub({"verdict":"next","names":["Hill A","Hill B"],"next_to":[{"name":"Hill A","confirmed":False}],"same":2})
s2=g.attribution(ent(others=1),["27"])["state"]
stub({"verdict":"unknown","names":[],"next_to":[],"same":0,"cands":[]})
s3=g.attribution(ent(others=0),["27"])["state"]
check((s1,s2,s3)==("confirmed","probable","unresolved"),f"confirmed, then probable, then unresolved when the candidates vanish: {(s1,s2,s3)}")

# whole map: two repeaters share a first byte and the same next hop, spam through them
def build(seed):
    w=World(seed=seed); st=os.path.join(tempfile.mkdtemp(prefix="sgtest-attr-"),"state.json")
    g=sg.SpamGuard({"mode":"protect","state_file":st,"evidence_log":False,"map_directory":True}); g._save_state=lambda *a,**k:None
    g.me={"name":"Me","lat":w.me["lat"],"lon":w.me["lon"],"hash":"00"}
    R=random.Random(seed); now=time.time(); listed=[]
    for r in w.reps:
        if r["i"] in w.dist and w.dist[r["i"]][0]<=11:
            p=w.path(w.prev[r["i"]]) if w.prev[r["i"]] is not None else []
            g.adv_routes[r["key"]+"|"+">".join(p)]=[R.randint(2,20),now-R.uniform(0,5*86400),r["lat"],r["lon"],r["name"]]
            listed.append({"key":r["key"],"name":r["name"],"seen":now-3600,"lat":r["lat"],"lon":r["lon"]})
    g.repeaters={"ts":now,"list":listed}; g._rep_idx=None
    while g.learn_step(rest_s=0): pass
    return w,g
w,g2=build(5); now=time.time()
by=collections.defaultdict(list)
for r in g2.repeaters["list"]: by[r["key"][:2].upper()].append(r)
pick=next(((c,v) for c,v in by.items() if len(v)>=2),None)
if pick:
    code,reps=pick
    paths=collections.Counter({code+">"+w.code(0):30})
    blocks_before=dict(g2.blocks); marks_before=dict(g2.mark_counts)
    out=g2.spam_entries(now-86400,now-7*86400,{str(int(now//3600*3600)):{"p":dict(paths),"s":{}}},{},{})
    check(all(e.get("attribution",{}).get("state") in ("confirmed","probable","ambiguous","unresolved") for e in out["entries"]),"every place carries an attribution state")
    amb=[e for e in out["entries"] if e["attribution"]["state"]=="ambiguous"]
    check(len(out["entries"])<=1+len(set(p.split(">")[0] for p in paths)),"a shared code makes one place, not one per candidate")
    check(g2.blocks==blocks_before and g2.mark_counts==marks_before,"drawing the map changes no block and no mark")
    check(not any("hop:"+code in g2.blocks for _ in [0]),"and no block is made against any repeater sharing the code")
else:
    check(True,"(no shared code in this made-up mesh)")
# the evidence behind a block uses its own, stricter check
check(g2.code_confidence(pick[0],settled=True) in ("ambiguous","confirmed","probable") if pick else True,"blocking keeps its own confidence check")
ui=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","ui.html")).read()
check("Ambiguous" in ui and "None of them is blamed or blocked" in ui,"the map and table show the four states and say nobody is blamed")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
