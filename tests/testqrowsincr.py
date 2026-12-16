# The Messages list reads the evidence log incrementally: new lines are added to what was already read, a
# half-written last line waits, and a rewritten file is read again from the start. Made-up messages only.
import sys, os, json, time, tempfile, logging
from harness import *
logging.disable(logging.WARNING)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
d=tempfile.mkdtemp(); day=time.strftime("%Y-%m-%d"); f=os.path.join(d,day+".jsonl")
def line(i): return json.dumps({"type":"msg","ts":time.time()-60+i,"packet":f"p{i}","sender":f"N{i}","text":f"hello {i}","channel":"Public"})+"\n"
open(f,"w").write("".join(line(i) for i in range(5)))
m=mock(); g=guard(m,floodguard=False); g.evidence=sg.EvidenceLog(d)
rows,_=g._q_rows(1); check(len(rows)==5,"first read")
with open(f,"a") as h: h.write(line(5)+line(6)[:20])
rows,_=g._q_rows(1); check([r["packet"] for r in rows][-1]=="p5","appended line read; half line waits")
with open(f,"a") as h: h.write(line(6)[20:])
rows,_=g._q_rows(1); check(len(rows)==7 and rows[-1]["packet"]=="p6","the rest of the line read once complete")
rows,_=g._q_rows(1); check(len(rows)==7,"nothing read twice")
os.remove(f); open(f,"w").write(line(9))
rows,_=g._q_rows(1); check([r["packet"] for r in rows]==["p9"],"a rewritten file is read again from the start")
check(sg.normalise("Qüarry  BELL!!")==sg.normalise("quarry bell"),"normalising still folds text (now cached)")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
