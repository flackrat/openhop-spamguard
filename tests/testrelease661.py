# 6.61.0: taking an answer back still works after a restart (and no message text is saved to do it); the FloodGuard
# what-if says which hours it cannot split by reason; incidents past the count limit say "at least". Made-up names.
import time, json, logging, hashlib
from harness import *
logging.disable(logging.CRITICAL)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)

# --- undo record survives a restart, holds no text
g=guard(mock())
key=g._undo_key("pkt-quarry-0001","Quarry Walker","a made-up line about slate and gravel")
check(key.startswith("u") and len(key)==16 and "slate" not in key,"the key is a short hash: %s"%key)
check(g._undo_key("pkt-quarry-0001","Other","different text")==key,"the packet decides the key when there is one")
g.blocks["blk-one"]={"kind":"text","value":"made up","expires":time.time()+3600,"source":"manual"}
g._undo_remember(key,{"block":"blk-one","let_in":"qx-sender"},"blk-one")
g._save_state(force=True)
import gzip
raw=gzip.decompress(open(g.cfg["state_file"]+".gz","rb").read())
check(b"slate" not in raw and b"gravel" not in raw,"no message text in the saved file")
g2=sg.SpamGuard(dict(g.file_cfg)); g2.rebuild_cfg()
check(g2.verdict_done.get(key,{}).get("block")=="blk-one","the answer is still there after a restart: %s"%g2.verdict_done)
check(g2._undo_did(key).get("block")=="blk-one","taking it back can find what it did")

# --- corrupt, oversized, expired or odd records are ignored
bad={"verdict_done":{"u1":"nope","u2":{"t":"x","block":"b"},"u3":{"t":time.time()-20*86400,"block":"old"},
     "u4":{"t":time.time(),"block":"b"*500},"u"+"z"*60:{"t":time.time(),"block":"ok"},"u5":{"t":time.time(),"block":"fine"}}}
g3=guard(mock()); g3._apply_state(bad)
check(list(g3.verdict_done)==["u5"],"only the sound record is kept: %s"%list(g3.verdict_done))

# --- fall back to the stamp on the block when the saved record was trimmed
g4=guard(mock()); g4.blocks["blk-two"]={"kind":"text","value":"made up","expires":time.time()+3600,"source":"manual","answer":"uabc"}
check(g4._undo_did("uabc")=={"block":"blk-two"},"the block's own stamp still finds it")

# --- the record is trimmed to a limit
g5=guard(mock())
for i in range(g5.UNDO_KEEP+25): g5._undo_remember("u%014d"%i,{"block":"b%d"%i})
check(len(g5.verdict_done)==g5.UNDO_KEEP,"kept to %d: %d"%(g5.UNDO_KEEP,len(g5.verdict_done)))

# --- FloodGuard what-if: hours that only have a total are called unknown, not counted as this limit
class Ev:
    def __init__(self): self.rows=[]
    def add(self,r): self.rows.append(dict(r))
    def flush(self,*a,**k): pass
now=time.time(); h=int(now//3600)*3600
m=mock(); g6=guard(m,floodguard=True); g6.poll_once(); g6.evidence=Ev()
level=float(g6.cfg.get("flood_busy_percent") or 15)
g6.fg.update(limit=12,since=now-3*86400)
g6.hist.clear()
g6.hist[str(h-3*3600)]={"m":50,"bz":level+1,"fc":7,"fcl":4,"fcu":3}
g6.hist[str(h-2*3600)]={"m":50,"bz":level+1,"fc":6}
g6.fg_long_watch(now)
ev=[x for x in g6.evidence.rows if x.get("event")=="check"]
check(bool(ev),"the watch wrote a record")
if ev:
    r=ev[0]
    check(r.get("stopped_in_freed_hours")==4 and r.get("stopped_in_freed_hours_other_limits")==3 and r.get("stopped_in_freed_hours_unknown")==6,"stops are split by reason, older hours say unknown: %s"%{k:v for k,v in r.items() if "stopped" in k})

# --- incident count limit: past the cap it says "at least"
import os, tempfile
d=tempfile.mkdtemp(prefix="sg-inc-")
R=[{"type":"msg","ts":now-3000+i*0.5,"sender":"ZK4WQ0RT","text":"w%d slate %d quarry"%(i,i*7),"path":["C4","9D"],"channel":"Public","random":True} for i in range(2100)]
with open(os.path.join(d,time.strftime("%Y-%m-%d")+".jsonl"),"w") as fh: fh.write("".join(json.dumps(r)+"\n" for r in R))
g7=guard(mock(),evidence_log=True,evidence_dir=d,listen_api_key="MADEUP-PAGE-KEY-0007")
dd=g7.quarantine({"status":"all","days":1,"limit":20})
zk=[r for r in dd["rows"] if r["sender"]=="ZK4WQ0RT"]
check(zk and zk[0].get("incident_more_capped") is True,"past the count limit it says so: %s"%[(r.get("incident_more"),r.get("incident_more_capped")) for r in zk[:1]])
print(f"{ok} passed, {fail} failed"); import sys; sys.exit(1 if fail else 0)
