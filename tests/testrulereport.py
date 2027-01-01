# The per-rule report on the Blocks page: counts only, never changes a block. Made-up names.
import time, logging
from harness import *
logging.disable(logging.CRITICAL)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
m=mock(); g=guard(m,floodguard=False); g.poll_once()
now=time.time()
g.blocks["text:quarry promo"]={"kind":"text","value":"quarry promo","source":"manual","created":now-3600,"expires":now+82800,"hits":3,"id":1}
rows=[{"ts":now-100*i,"packet":"p%d"%i,"sender":"Quarry %d"%(i%2),"text":"Quarry promo %d"%i,"caught_by":"text:quarry promo","caught_kind":"text","own":False} for i in range(4)]
rows.append({"ts":now-5*86400,"packet":"old","sender":"Quarry Z","text":"gone","caught_by":"text:ended rule","caught_kind":"text","own":False})
rows.append({"ts":now-50,"packet":"mine","sender":"Quarry Me","text":"x","caught_by":"text:quarry promo","caught_kind":"text","own":True})
g._q_rows=lambda days:(rows,"memory")
g.labels["p0"]="spam"; g.labels["p1"]="spam"; g.labels["p2"]="not_spam"
blocks_before=dict(g.blocks)
rep=g.rule_report()
r=next(x for x in rep if x["key"]=="text:quarry promo")
check(r["messages"]==4 and r["names"]==2 and r["spam"]==2 and r["genuine"]==1,"counts add up: %s"%r)
check(r["live"] and r["catching"] and r["hold_hours"]==24.0,"a live, catching rule with its hold time: %s"%r)
e=next(x for x in rep if x["key"]=="text:ended rule")
check(not e["live"] and not e["catching"] and e["describe"] and "ended rule" not in e["describe"],"an ended, quiet rule says so, in plain words: %s"%e["describe"])
check(all(x["key"]!="mine" for x in rep) and r["messages"]==4,"your own messages are left out")
check(r["repeats"]==2 and r["spam_rate"]==67 and r["age_days"]==0.0,"repeats, spam rate and age: %s"%{k:r[k] for k in ("repeats","spam_rate","age_days")})
check(e["spam_rate"] is None and e["age_days"] is None,"no answers or no block: nothing made up")
check(g.blocks==blocks_before,"reading the report changes no block")
check(g.rule_report() is rep,"the report is kept for a couple of minutes")
check("rule_report" in g.status(),"the status carries it") if hasattr(g,"status") else None
print(f"{ok} passed, {fail} failed")
