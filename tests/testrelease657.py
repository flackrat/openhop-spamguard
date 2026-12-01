# 6.57.0: show what SpamGuard did. Messages counts and lists what was left off Missed spam; Blocks shows a renewed
# hold's history; replay flags say how far the packet came and whether it came the same way; lookalike suggestions
# say how alike each name is; each experimental setting says what it did in the last 7 days. Made-up names only.
import sys, os, time, json, logging
from harness import *
logging.disable(logging.WARNING)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)

# --- left off Missed spam: counted and listable
m=mock(); g=guard(m); g.poll_once()
g.botsafe_channels.add("#quarrytest"); g.apply_settings({"newcomer_quiet":True})
now=time.time()
rows=[{"ts":now-60,"packet":"p1","sender":"QX7QA2B9","text":"Good morning all","random":True,"known":False,"channel":"Public","path":["A1"],"way_known":2,"new_via":1},
      {"ts":now-50,"packet":"p2","sender":"QZ8QB3C1","text":"test test","random":True,"known":False,"channel":"#quarrytest","path":["A1"],"way_known":0,"new_via":1},
      {"ts":now-40,"packet":"p3","sender":"QY9QC4D2","text":"Good evening all","random":True,"known":False,"channel":"Public","path":["B2"],"way_known":0,"new_via":1}]
g._q_rows=lambda days:(rows,"memory")
q=g.quarantine({"status":"all"})
check(q["counts"]["unlisted_new"]==1 and q["counts"]["unlisted_botsafe"]==1,"counts what was left off: %s"%q["counts"])
check(q["counts"]["letthrough"]==1,"the other one is still under Missed spam")
q=g.quarantine({"status":"unlisted"})
check(sorted(r["packet"] for r in q["rows"])==["p1","p2"],"and lists them: %s"%[r["packet"] for r in q["rows"]])

# --- Blocks: a renewed hold's history
m=mock(); g=guard(m,renew_holds=True,punct_names=False); g.poll_once()
now=time.time()
g.blocks["r1"]={"kind":"repeat","value":"Quarry slogan","source":"slowrepeat","created":now-86400,"expires":now-1,"hits":40,"last_spam":now-3600,"reason":"Sent all day","id":g._new_id()}
g._expire_blocks(now)
b=[x for x in g.status()["blocks"] if x["key"]=="r1"]
check(b and b[0]["renewed"]==1 and b[0]["last_spam"]==now-3600 and b[0]["created"]==now-86400,"Blocks says it was renewed, when made and when it last caught spam: %s"%(b and b[0]))
wk=g.status()["experimental_week"]
check(wk["renew_holds"]["on"] and wk["renew_holds"]["n"]==1 and "1 hold renewed" in wk["renew_holds"]["text"],"its setting says what it did this week: %s"%wk["renew_holds"])
check(not wk["punct_names"]["on"] and wk["punct_names"]["n"]==0,"settings that are off say nothing")

# --- punctuation names counted for the weekly line
m=mock(); g=guard(m,punct_names=True); g.poll_once()
m.add("Q*9XC1DT","quarry sale today",["A1","B2"]); m.add("Quarry Ann","morning",["A1","B2"]); g.poll_once()
check(g.experimental_week()["punct_names"]["n"]==1,"one message counted as made up only because of the new check")

# --- newcomer_quiet counted once messages have settled
m=mock(); g=guard(m,newcomer_quiet=True); g.poll_once()
g.known["Quarry Ann"]=[time.time()-86400,time.time()-3600,5]
m.add("Quarry Ann","hello from the quarry",["A1","B2"],ago=400); g.poll_once()
m.add("QX7QA2B9","Good morning all",["A1","C3"],ago=300); g.poll_once()
e=[x for x in g.events if x.sender=="QX7QA2B9"][0]; e.random=True
g._xp_count(list(g.events)); g._xp_count(list(g.events))
check(g.experimental_week()["newcomer_quiet"]["n"]==1,"a new arrival left off Missed spam is counted once: %s"%g.experimental_week()["newcomer_quiet"])

# --- replay flags: how far, and the same way or not
m=mock(); g=guard(m,replay_watch=True); g.poll_once()
h=os.urandom(8).hex(); t0=time.time()-3600; pl=enc("Quarry Ann","meet at the quarry gate")
m.packets.append({"id":900,"timestamp":t0,"type":5,"payload":pl,"packet_hash":h,"original_path":json.dumps(["A1","B2"]),"is_duplicate":False}); g.poll_once()
m.packets.append({"id":901,"timestamp":time.time(),"type":5,"payload":pl,"packet_hash":h,"original_path":json.dumps(["C3","D4","E5"]),"is_duplicate":False}); g.poll_once()
f=g.rw_flags[-1]
check(f["hops"]==3 and f["first_way"]=="A1" and f["same_way"] is False,"a replay from a different way says so: %s"%f)
lt=g.status()["replay_watch"]["latest"][0]
check(lt["first_way"]=="A1" and lt["hops"]==3,"and Overview shows it")
check(g.experimental_week()["replay_watch"]["n"]==1,"counted for its setting")

# --- lookalikes say how alike
m=mock(); g=guard(m); g.poll_once()
for n in ("Quarry Q is a fraudster 🦊","Quarry Q is*a fraudster 🦊","Quarry Bob"):
    g.known[n]=[time.time()-600,time.time()-60,3]
g.action("watch",{"name":"Quarry Q is a fraudster 🦊","on":True})
r=g.people({"show":"watch"})["rows"][0]
check(r["lookalikes"]==["Quarry Q is*a fraudster 🦊"] and r["lookalike_pct"] and r["lookalike_pct"][0]>=90,"each suggestion says how alike it is: %s %s"%(r["lookalikes"],r["lookalike_pct"]))
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
