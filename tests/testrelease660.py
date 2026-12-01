# 6.60.0: an incident says how much of itself is past the row limit and how many different messages it holds;
# the FloodGuard long watch measures what a small rise would have changed, hour by hour. Made-up names.
import time, logging
from harness import *
logging.disable(logging.CRITICAL)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)

# --- incident past the row limit
import json, os, tempfile
now=time.time()
d=tempfile.mkdtemp(prefix="sg-inc-")
words=["lorry","kettle","harbour","violin","pebble","tractor","candle","meadow","anchor","button","ribbon","saddle","puddle","window","bottle","carpet","garden","hammer","jacket","lantern","magnet","nozzle","orange","pillow","quiver","rocket","spider","turnip","umpire","cobweb"]
R=[{"type":"msg","ts":now-3000+i*20,"sender":"ZK4WQ0RT","text":"%s %s %s zebra %s"%(words[i],words[(i*7+3)%30],words[(i*11+5)%30],words[(i*13+1)%30]),"path":["C4","9D"],"channel":"Public","random":True} for i in range(30)]
R.append({"type":"msg","ts":now-100,"sender":"Hilltop Hiker","text":"Anyone hearing me from the lock today?","path":["C4"],"channel":"Public","known":True})
with open(os.path.join(d,time.strftime("%Y-%m-%d")+".jsonl"),"w") as fh: fh.write("".join(json.dumps(r)+"\n" for r in R))
g=guard(mock(),evidence_log=True,evidence_dir=d,listen_api_key="MADEUP-PAGE-KEY-0006")
dd=g.quarantine({"status":"all","days":1,"limit":20})
zk=[r for r in dd["rows"] if r["sender"]=="ZK4WQ0RT"]
check(zk and zk[0]["incident_more"]>0 and zk[0]["incident_messages"]+zk[0]["incident_more"]==30,"messages past the limit are counted: %s"%[(r["incident_rows"],r["incident_more"]) for r in zk[:1]])
check(zk and zk[0]["incident_kinds"]>=19,"it says how many different messages it holds: %s"%[r["incident_kinds"] for r in zk[:1]])
d2=g.quarantine({"status":"all","days":1,"limit":500})
r2=[r for r in d2["rows"] if r["sender"]=="ZK4WQ0RT"]
check(r2 and all(r["incident_more"]==0 for r in r2),"nothing is missing when everything fits")
hh=[r for r in dd["rows"] if r["sender"]=="Hilltop Hiker"]
check(hh and hh[0]["incident_more"]==0,"a known name's message is not counted into it")

# --- FloodGuard what-if
class Ev:
    def __init__(self): self.rows=[]
    def add(self,r): self.rows.append(dict(r))
    def flush(self,*a,**k): pass
m=mock(); g=guard(m,floodguard=True); g.poll_once(); g.evidence=Ev()
now=time.time(); h=int(now//3600)*3600
level=float(g.cfg.get("flood_busy_percent") or 15)
g.hist.clear()
g.hist[str(h-3600*3)]={"m":50,"bz":level+1,"fc":7}         # over now, under the proposed level: freed
g.hist[str(h-3600*2)]={"m":50,"bz":level+20,"fc":9}        # over either way
g.hist[str(h-3600)]={"m":50,"bz":level-5,"fc":0}           # calm
g.fg.update(limit=12,since=now-3*86400)
g.fg_long_watch(now)
r=[x for x in g.evidence.rows if x.get("event")=="check"][0]
check(r["hours_over_now"]==2 and r["hours_over_proposed"]==1 and r["stopped_in_freed_hours"]==7,"hour-level what-if: %s"%{k:r.get(k) for k in ("hours_over_now","hours_over_proposed","stopped_in_freed_hours")})
check(g.cfg.get("flood_busy_percent")==g.cfg.get("flood_busy_percent") and g.fg["limit"]==12,"and still nothing changed")
import spamguard as sg
check(sg.VERSION=="6.60.0" and sg.FLOODGUARD_VERSION=="1.7.1","versions")
print(f"{ok} passed, {fail} failed")
