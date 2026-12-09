# Four assurance tests that change no behaviour (6.68.0): restart relief, strict-label replay matrix,
# airtime versus volume, and combined deception. All names and messages are made up.
import sys, os, json, logging, time, tempfile
from harness import *
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import replay
logging.disable(logging.CRITICAL)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)

# 1. Restart relief: what the operator relieved stays relieved, and what they started keeps its time
m=mock(); g=guard(m,floodguard=False)
g.action("lockdown",{"minutes":20}); g._save_state(force=True)
g2=sg.SpamGuard(dict(g.file_cfg)); g2.VERIFY_ADVERTS=False
left=g2.blocks.get("lockdown",{}).get("expires",0)-time.time()
check(1000<left<=1200,f"a lockdown you started keeps its remaining time across a restart ({left:.0f} s)")
g2.action("lockdown",{"minutes":0}); g2._save_state(force=True)
g3=sg.SpamGuard(dict(g.file_cfg)); g3.VERIFY_ADVERTS=False
check("lockdown" not in g3.blocks,"a lockdown you ended does not come back after a restart")
now=time.time()
g3.blocks["text:x1"]={"kind":"text","value":"made up spam line number one","source":"campaign","reason":"t","expires":now+3600,"created":now}
g3.blocks.pop("text:x1")
g3.suppressed["text:x1"]=now+86400; g3._save_state(force=True)
g4=sg.SpamGuard(dict(g.file_cfg)); g4.VERIFY_ADVERTS=False
check("text:x1" not in g4.blocks and g4.suppressed.get("text:x1",0)>now,"a block you removed stays removed, and is not re-made for the time you set")

# 2. Strict-label replay matrix: when two files answer the same message differently, strict leaves it out
def mk(rows):
    f=tempfile.NamedTemporaryFile("w",suffix=".jsonl",delete=False)
    for r in rows: f.write(json.dumps(r)+"\n")
    f.close(); return f.name
T=time.time()-3600
msg=lambda i: {"type":"msg","ts":T+i,"packet":f"p{i}","sender":f"Name{i}","text":f"hello number {i}","channel":"Public","path":["A1"]}
A=mk([msg(1),msg(2),msg(3),{"type":"label","packet":"p1","label":"spam"},{"type":"label","packet":"p2","label":"spam"},{"type":"label","packet":"p3","label":"not_spam"}])
B=mk([msg(1),msg(2),msg(3),{"type":"label","packet":"p1","label":"spam"},{"type":"label","packet":"p2","label":"not_spam"}])
C=mk([msg(1),msg(2),msg(3),{"type":"label","packet":"p2","label":"spam"}])
for files,strict,expect,why in (
    ((A,B),False,{"p1":"spam","p2":"not_spam","p3":"not_spam"},"loose: the later file's answer wins"),
    ((A,B),True,{"p1":"spam","p3":"not_spam"},"strict: the disagreeing answer (p2) is left out, the rest kept"),
    ((B,A),False,{"p1":"spam","p2":"spam","p3":"not_spam"},"loose: reversing the files reverses the winner"),
    ((B,A),True,{"p1":"spam","p3":"not_spam"},"strict: file order no longer matters"),
    ((A,C),True,{"p1":"spam","p2":"spam","p3":"not_spam"},"strict: agreement between files is kept"),
    ((A,),True,{"p1":"spam","p2":"spam","p3":"not_spam"},"strict with one file changes nothing")):
    _,labels,_,_,_=replay.load_all(list(files),strict)
    check(labels==expect,f"{why}: {labels}")
check(len(replay.load_all([A,B],False) and replay.load_all.collisions)==1,"the run counts one disagreement between the files")

# 3. Airtime versus volume: the same number of packets takes more airtime when they are longer
def hours(g,length,n):
    for i in range(n): g.fg_observe({"timestamp":time.time()-600+i,"length":length,"route":1,"type":5,"original_path":["A1"]})
    h=list(g.hist.values()); return sum(x.get("pk",0) for x in h), sum(x.get("ar",0) for x in h)
m=mock(); g=guard(m,floodguard=True); g.radio={"spreading_factor":8,"bandwidth":62500,"coding_rate":5}
pk_s,ar_s=hours(g,30,50)
m=mock(); g=guard(m,floodguard=True); g.radio={"spreading_factor":8,"bandwidth":62500,"coding_rate":5}
pk_l,ar_l=hours(g,120,50)
m=mock(); g=guard(m,floodguard=True); g.radio={"spreading_factor":8,"bandwidth":62500,"coding_rate":5}
pk_f,ar_f=hours(g,30,200)
check(pk_s==pk_l==50 and pk_f==200,f"packet counts are as sent ({pk_s}, {pk_l}, {pk_f})")
check(ar_l>2*ar_s,f"the same count of longer packets takes much more airtime ({ar_s} ms against {ar_l} ms)")
check(abs(ar_f/ar_s-4)<0.3,f"four times the short packets takes about four times the airtime ({ar_f/ar_s:.2f})")

# 4. Combined deception: a disguised flood from many names does not teach SpamGuard that the flood is genuine
m=mock(); g=guard(m,floodguard=False,known_min_msgs=500,known_min_minutes=100000); g.apply_settings({"mode":"protect"}); g.last_sync=0; g.sync_pending=True; g.poll_once()
BASE="Free tokens for everyone who joins the new mesh group today, claim yours now before they run out"
import random; random.seed(5)
def flip(t): return "".join(c.upper() if random.random()<0.2 else c for c in t)
for i in range(6):
    m.add(f"Visitor {i}",flip(BASE),[f"{i+1}C"],ago=300-i*30); g.last_sync=0; g.sync_pending=True; g.poll_once()
check("lockdown" in g.blocks,"disguised copies from six names start the short newcomer hold")
check(not g.is_known("Visitor 0"),"saying the same thing six times does not make a name known")
check(g.blocks.get("lockdown",{}).get("source")=="auto-lockdown","the hold is marked automatic, not yours")
print(f"{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
