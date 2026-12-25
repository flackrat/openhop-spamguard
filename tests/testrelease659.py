# 6.59.0: FloodGuard watches, and only watches, what a small capped rise of the busy level would do once its
# flood limit has been on for more than two days. Nothing is changed; the record is for tuning later.
import sys, os, time, json, logging
from harness import *
logging.disable(logging.WARNING)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)

class Ev:
    def __init__(self): self.rows=[]
    def add(self,r): self.rows.append(dict(r))
    def flush(self,*a,**k): pass

def setup(**over):
    m=mock(); g=guard(m,floodguard=True,**over); g.poll_once(); g.evidence=Ev(); return m,g

now=time.time()
# --- not yet two days: nothing recorded
m,g=setup()
g.fg.update(limit=12,since=now-3600)
before=(g.cfg.get("flood_busy_percent"),dict(g.settings))
g.fg_long_watch(now)
check(not g.evidence.rows and "long_watch" not in g.fg,"nothing before the limit has lasted two days")

# --- over two days: one record, the limit and settings untouched
g.fg.update(limit=12,since=now-3*86400)
g.fg_long_watch(now)
rows=[r for r in g.evidence.rows if r.get("type")=="floodguard_watch"]
check(len(rows)==1 and rows[0]["event"]=="check","one check record after two days: %s"%rows)
check(rows and rows[0]["verdict"] in ("would_raise","at_ceiling","spam_active"),"it says what it would have done")
check((g.cfg.get("flood_busy_percent"),dict(g.settings))==before and g.fg["limit"]==12,"and nothing was changed")
check(g.fg["long_watch"]["checks"]==1,"counted")

# --- not again within six hours; again after
g.fg_long_watch(now+3600)
check(len([r for r in g.evidence.rows if r.get("event")=="check"])==1,"no second record inside six hours")
g.fg_long_watch(now+7*3600)
check(len([r for r in g.evidence.rows if r.get("event")=="check"])==2,"another after six hours")

# --- active spam: it would not raise
m,g=setup(); g.fg.update(limit=12,since=now-3*86400)
g.hist[str(int(now//3600*3600))]={"m":300,"c":200,"x":0,"g":0,"a":0.0,"h":{},"fc":5}
g.fg_long_watch(now)
r=[r for r in g.evidence.rows if r.get("event")=="check"][0]
check(r["verdict"]=="spam_active" and r["proposed"] is None,"with spam being caught it would not raise: %s"%r)

# --- already at the ceiling
m,g=setup(); g.fg.update(limit=12,since=now-3*86400); g.cfg["flood_busy_percent"]=sg.SpamGuard.BUSY_SITE_CEILING
g.fg_long_watch(now)
r=[r for r in g.evidence.rows if r.get("event")=="check"][0]
check(r["verdict"]=="at_ceiling","at the ceiling it would not raise: %s"%r)

# --- limit lifted: summary kept, watch closed, end record written
g.fg["limit"]=None; g.fg_long_watch(now+10)
check("long_watch" not in g.fg and g.fg.get("long_last",{}).get("checks")==1,"summary kept when the limit lifts")
check(any(r.get("event")=="ended" for r in g.evidence.rows),"end record written")

# --- status, persistence, records hold no names
st=g.fg_status()
check(st["long_watch"] and st["long_watch"]["active"] is False,"status shows the last watch")
m,g=setup(); g.fg.update(limit=12,since=now-3*86400); g.fg_long_watch(now)
s=g.fg_status()["long_watch"]
check(s["active"] and s["checks"]==1,"status shows a live watch")
g._save_state(force=True); g._save_join()
st2=read_state(g.cfg["state_file"])
text=json.dumps(st2)
check("long_watch" in text,"the watch survives a restart")
check(all(set(r)<= {"type","event","verdict","on_hours","limit","level","proposed","busy","flood_share","peak","stopped_24h","caught_24h","messages_24h","checks","would_raise","ts","hours_over_now","hours_over_proposed","stopped_in_freed_hours","stopped_by_hops","stopped_in_freed_hours_other_limits","stopped_in_freed_hours_unknown","stopped_by_hops_all_limits","top_way_in_share","thin_data","messages_over_by","direct_24h"} for r in g.evidence.rows if r.get("type")=="floodguard_watch"),"records hold only numbers")

# --- off when FloodGuard is off
m,g=setup(); g.cfg["floodguard"]=False; g.fg.update(limit=12,since=now-3*86400); g.fg_long_watch(now)
check(not [r for r in g.evidence.rows if r.get("event")=="check"],"nothing recorded with FloodGuard off")

check(tuple(map(int,sg.VERSION.split(".")))>=(6,59,0) and tuple(map(int,sg.FLOODGUARD_VERSION.split(".")))>=(1,7,0),"versions")
print(f"{ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
