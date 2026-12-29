# 6.94.0: saving under bad luck. The power goes in the middle of a save, or a step of it fails (a full card): the save
# before it is still whole, an answer is never half there, Health says a save failed, and the next one works. Made up.
import glob, json, logging, os, random, signal, subprocess, sys, time
from harness import *
logging.disable(logging.WARNING)
ok=fail=0
_mock=mock
def mock():
    m=_mock(); m.srv.handle_error=lambda *a: None   # SpamGuard is killed while talking to it, on purpose
    return m
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
T=time.time()
child='''
import sys,os,time,json; sys.path.insert(0,os.getcwd())
from harness import *
import logging; logging.disable(50)
g=sg.SpamGuard(json.loads(sys.argv[1])); g.loop=None
print("go",flush=True); i=0
while True:
    i+=1; n=f"Quarry N{i}"; g.known[n]=[time.time()-9e5,time.time(),40]; g.allow_senders.add(n); g._trust_event(n,None,"everywhere","p")
    g.give_verdict({"verdict":"spam","sender":n,"text":f"quarry words number {i} for the test today","packet":f"p{i}","path":"AB>CD","channel":"Public","status":"genuine","confirm":True})
    g._save_state(force=True)
'''
bad=[]; loads=[]; R=random.Random(3)
g=guard(mock()); [g.known.update({f"Quarry K{j}":[T-9e5,T,50]}) for j in range(1500)]; save_now(g); f=dict(g.file_cfg)
for r in range(10):
    p=subprocess.Popen([sys.executable,"-c",child,json.dumps(f)],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL); p.stdout.readline(); time.sleep(R.uniform(.05,.6)); p.send_signal(signal.SIGKILL); p.wait()
    x=sg.SpamGuard(dict(f)); loads.append(x.save_seq)
    if len(x.known)<1500: bad.append((r,"lost data",len(x.known)))
    if getattr(x,"_state_unreadable",False): bad.append((r,"unreadable"))
    for n,c in x.mark_counts.items():   # each saved answer is whole: mark, record, trust ended, label
        i=n[8:]
        if n in x.allow_senders or not x.labels.get("p"+i) or not any(d.get("who")==n and "*" in d.get("lost",{}) for d in x.verdict_done.values()): bad.append((r,"half an answer",n))
check(not bad and loads[-1]>loads[0],f"ten power cuts in the middle of saving: every time a whole save comes back ({bad[:3]}, saves {loads[0]} to {loads[-1]})")
# failures at each step of a save
for step in ("open","write","fsync","replace1","replace2","gzip"):
    g=guard(mock()); g._grant_trust("Quarry Ann","Public","everywhere","p"); save_now(g); g.action("unallow_sender",{"sender":"Quarry Ann"}); g.allow_senders.add("Quarry New")
    good=sg.SpamGuard(dict(g.file_cfg)); O=dict(open=os.open,fsync=os.fsync,replace=os.replace,fdopen=os.fdopen,compress=sg.gzip.compress); n=[0]
    def boom(*a,**k): raise OSError(28,"made-up full disk")
    if step=="open": sg.os.open=lambda p,*a,**k: boom() if ".tmp" in str(p) else O["open"](p,*a,**k)
    if step=="write":
        class W:
            def __init__(s,f): s.f=f
            def __enter__(s): return s
            def __exit__(s,*a): s.f.close()
            def write(s,d): s.f.write(d[:len(d)//2]); boom()
        sg.os.fdopen=lambda *a,**k: W(O["fdopen"](*a,**k))
    if step=="fsync": sg.os.fsync=boom
    if step=="gzip": sg.gzip.compress=boom
    if step.startswith("replace"):
        def rp(a,b):
            n[0]+=1
            return boom() if n[0]==int(step[-1]) else O["replace"](a,b)
        sg.os.replace=rp
    g._save_failed_at=0; g._save_state(force=True)
    os.open,os.fsync,os.replace,os.fdopen,sg.gzip.compress=O["open"],O["fsync"],O["replace"],O["fdopen"],O["compress"]
    h=g.health(); said=any("save" in w for w in h.get("warnings",[])+h.get("problems",[])); x=sg.SpamGuard(dict(g.file_cfg)); left=glob.glob(g.file_cfg["state_file"]+"*.tmp")
    check(x.save_seq==g.save_seq-1 and said and not left,f"a save that fails at {step}: the one before is whole, Health says so, nothing is left lying about ({x.save_seq} of {g.save_seq}, {said}, {left})")
    g._save_failed_at=0; save_now(g); y=sg.SpamGuard(dict(g.file_cfg))
    check("Quarry New" in y.allow_senders and "Quarry Ann" not in y.allow_senders and not getattr(g,"_save_failures",0),f"and the next save works ({step})")
print(f"testcrash694: {ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
