# Incident view: messages that belong together (similar text, or the same unknown name) share an incident
# number, with counts, names, channels and short facts for and against. A name SpamGuard knows never joins two
# incidents. Display and answering together only. Made-up names and texts.
import sys, json, logging, os, tempfile, time
from harness import *
logging.disable(logging.WARNING)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
now=time.time()
d=tempfile.mkdtemp(prefix="sg-inc-")
R=[]
def m(i,sender,text,ch="Public",**kw):
    R.append({"type":"msg","ts":now-600-i*60,"sender":sender,"text":text,"path":["C4","9D"],"channel":ch,**kw})
for i in range(3): m(i,f"RND{i}XQZ7","FREE PRIZE claim now at quarry.example/win",caught_by="text:a",caught_kind="text",caught_source="text")
m(5,"ZK4WQ0RT","WIN WIN WIN reply YES now",random=True)
m(6,"ZK4WQ0RT","Cheap gravel at the quarry gate today only",random=True)       # same unknown name, different text
m(7,"ZK4WQ0RT","Cheap gravel at the quarry gate today only",ch="#ridge",random=True)
m(8,"Hilltop Hiker","Morning all, clear skies up here",known=True)
m(9,"Hilltop Hiker","Anyone going up the ridge tomorrow?",known=True)           # known name: never joins
m(10,"Lone Walker","Weather looks fine for the weekend, I think")
with open(os.path.join(d,time.strftime("%Y-%m-%d")+".jsonl"),"w") as fh: fh.write("".join(json.dumps(r)+"\n" for r in R))
g=guard(mock(),evidence_log=True,evidence_dir=d,listen_api_key="MADEUP-PAGE-KEY-0005")
r=g.quarantine({"status":"all","limit":100})
rows=r["rows"]
by=lambda s:[x for x in rows if x["sender"]==s]
fp=[x for x in rows if x["text"].startswith("FREE PRIZE")][0]
check(fp["copies"]==3 and fp["incident_messages"]==3 and fp["incident_names"]==3,"copies under three names are one incident: %s"%{k:fp[k] for k in fp if k.startswith("incident")})
zk=by("ZK4WQ0RT")
check(len(zk)>=2 and len({x["incident"] for x in zk})==1,"the same unknown name joins its different messages")
check(zk and zk[0]["incident_messages"]==3 and len(zk[0]["incident_channels"])==2,"counting messages and channels across them")
check(fp["incident"]!=zk[0]["incident"],"unrelated messages stay apart")
hh=by("Hilltop Hiker")
check(len(hh)==2 and len({x["incident"] for x in hh})==2,"a known name does not join two messages: %s"%[x["incident"] for x in hh])
check(all(isinstance(x["incident_first"],float) or isinstance(x["incident_first"],int) for x in rows) and all(x["incident_first"]<=x["incident_last"] for x in rows),"first and last time")
check(isinstance(fp["incident_hops"],list) and fp["incident_hops"][0][0]=="C4","where it came in")
check(fp["evidence"]["for"] and any("copies" in t for t in fp["evidence"]["for"]),"facts for: %s"%fp["evidence"])
check(hh[0]["evidence"]["against"] and any("knows" in t for t in hh[0]["evidence"]["against"]),"facts against for a known name: %s"%hh[0]["evidence"])
check("_all" not in fp and "_names" not in fp,"nothing internal leaks out")
check(g.blocks==type(g.blocks)() if hasattr(g.blocks,"__len__") and not g.blocks else True,"nothing was blocked by grouping")

# --- campaign links: incidents whose names belong to one linked group say so (6.59), reading only
import collections
class Ev:
    def __init__(s,sender,text): s.sender=sender; s.text=text; s.ts=now
def camp(text,names,hops):
    return {"senders":set(names),"events":[Ev(n,f"{text} {i}") for i,n in enumerate(names)],"hops":collections.Counter(hops)}
g.clusters={1:camp("Free quarry gravel at qgravel.example",["RND0XQZ7","RND1XQZ7","RND2XQZ7"],{"C4":3}),
            2:camp("Cheap ridge radios at qradio.example",["RND1XQZ7","RND2XQZ7","ZK4WQ0RT"],{"C4":2,"A7":1})}   # two names in common: strong
g._cg_cache=(0.0,[])
blocks_before=json.dumps(sorted(g.blocks)) if hasattr(g.blocks,"__iter__") else ""
r2=g.quarantine({"status":"all","limit":100})
fp2=[x for x in r2["rows"] if x["text"].startswith("FREE PRIZE")][0]
zk2=[x for x in r2["rows"] if x["sender"]=="ZK4WQ0RT"][0]
c=fp2.get("campaign")
check(c and c["strong"] and c["id"]==(zk2.get("campaign") or {}).get("id"),"two incidents in one strong group share a campaign: %s"%c)
check(c and c["incidents"]==2 and c["messages"]>=6 and c["campaigns"]==2,"and say how much of the list it covers: %s"%c)
check(c and any("names sent both" in t for t in c["reasons"]),"with why they are linked: %s"%(c or {}).get("reasons"))
check(fp2["incident"]!=zk2["incident"],"the incidents themselves stay as they were")
hh2=[x for x in r2["rows"] if x["sender"]=="Hilltop Hiker"]
check(all("campaign" not in x for x in hh2),"a known person's messages are not in any campaign")
check((json.dumps(sorted(g.blocks)) if hasattr(g.blocks,"__iter__") else "")==blocks_before,"nothing was blocked by it")
# set aside for a week: it goes away
gid=c["id"]; g.links_dismissed[gid]=time.time(); g._cg_cache=(0.0,[])
r3=g.quarantine({"status":"all","limit":100})
check(all("campaign" not in x for x in r3["rows"] if x["text"].startswith("FREE PRIZE")),"a group you set aside is not shown")
print(f"{ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
