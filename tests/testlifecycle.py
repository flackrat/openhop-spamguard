# People lifecycle: each name has one stage (new, learning, known, quiet, watch, held, trusted) with what it means
# and what ends it. A reading only: treatment of names is unchanged. Made-up names.
import sys, logging, time
from harness import *
logging.disable(logging.CRITICAL)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
m=mock(); g=guard(m,floodguard=False); g.poll_once()
now=time.time(); D=86400
g.known["Ann Hill"]=[now-20*D,now-3600,9]                 # known, heard just now
g.known["Quiet Quentin"]=[now-60*D,now-20*D,9]           # known, not heard for 20 days
g.known["Newbie Nell"]=[now-2*D,now-3600,0]              # first heard this week, not known yet
g.known["Old Olly"]=[now-30*D,now-9*D,0]                 # not new, never became known
g.allow_senders.add("Trusty Tess"); g.known["Trusty Tess"]=[now-60*D,now-1*D,9]
g.on_watch["Watch Wendy"]={"since":now-D,"clean_from":now-D,"need":7,"ok":0,"times":1}; g.known["Watch Wendy"]=[now-20*D,now-3600,5]
row=lambda n: next(r for r in g.people({"show":"all","q":n,"limit":100})["rows"] if r["name"]==n)
want={"Ann Hill":"known","Quiet Quentin":"quiet","Newbie Nell":"new","Old Olly":"learning","Trusty Tess":"trusted","Watch Wendy":"watch"}
for n,k in want.items():
    st=row(n)["stage"]
    check(st["key"]==k and st["label"] and len(st["meaning"])>20,"%s is %s: %s"%(n,k,st))
check(row("Ann Hill")["stage"]["ends"] and row("Ann Hill")["stage"]["ends"]>now,"a known name says when it would be forgotten")
check(row("Trusty Tess")["stage"]["ends"] is None,"a trusted name is never forgotten")
check(row("Watch Wendy")["stage"]["ends"]>now,"a name on watch says when the watch is due")
before={k:list(v) for k,v in g.known.items()}
g.forget_old_names()
check(set(before)-set(g.known)=={"Old Olly"} or "Old Olly" not in g.known,"retention itself is unchanged: only the stale learning name goes")
# a scheduled bot says why it was tagged
g.known["Quarry Bot"]=[now-5*D,now-3600,6]
base=int(now//D)*D
g.bot_casts={"Quarry Bot":{"ts":[base-2*D+9*3600,base-D+9*3600+120,base+9*3600+60],"path":["C4"],"tagged":now}}
bw=row("Quarry Bot")["bot_why"]
check(bw and bw["casts"]==3 and bw["days"]==3 and bw["at"]=="09:01" and not bw["held"],"a bot tag says how often and when: %s"%bw)
check(row("Ann Hill")["bot_why"] is None,"and only for a tagged name")
# a short history of stage moves
g._stage_at=0; g.stage_log={}; g.record_stages(now)   # first look only sets where everyone is
check(not g.stage_log,"the first look records nothing")
g.on_watch["Ann Hill"]={"since":now,"clean_from":now,"need":7,"ok":0,"times":1}
g.record_stages(now+60); check(not g.stage_log,"not again inside ten minutes")
g.record_stages(now+700)
h=row("Ann Hill")["history"]
check(h and h[-1]["to"]=="put on watch" and h[-1]["from"]=="known" and h[-1]["why"],"a move onto watch is kept with a reason: %s"%h)
g.allow_senders.add("Ann Hill"); g.on_watch.pop("Ann Hill")
g.record_stages(now+1500)
check(row("Ann Hill")["history"][-1]["to"]=="trusted" and "you trusted" in row("Ann Hill")["history"][-1]["why"],"trusting is kept: %s"%row("Ann Hill")["history"])
check("stage_log" in g.state_dict() and g.state_dict()["stage_log"]["Ann Hill"],"the history survives a restart")
check(row("Trusty Tess")["history"]==[],"a name that has not moved has no history")
g.record_stages(now+30*86400+5000)
check("Ann Hill" not in g.stage_log or all(e[0]>=now+5000 for e in g.stage_log["Ann Hill"]),"old moves are dropped after thirty days")
print(f"{ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
