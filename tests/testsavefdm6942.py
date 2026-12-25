# 6.94.2: a save writes its data out once, byte for byte what writing it twice gave, and FloodGuard's hourly count of the
# direct messages it held (counts only, nothing about who or what). Made-up values.
import gzip, json, logging, sys, time
from harness import *
logging.disable(logging.CRITICAL)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
T=time.time()
# --- the save
m=mock(); g=guard(m); g.poll_once()
for i in range(300): g.known[f"Quarry {i} é 雪 \\\" }}"]=[T-9e5,T-60,i]
g.known['Quarry "save_seq":0}']=[T-9e5,T-60,3]   # looks like the end of the file, but isn't
g._save_state(force=True); g._save_join()
real=json.dumps; big=[]
def count(o,*a,**k):
    r=real(o,*a,**k)
    if isinstance(o,dict) and "save_seq" in o: big.append((dict(o),r))
    return r
for n in range(12):   # the number grows from one digit to two on the way
    g.known["Quarry 1"]=[T,T,n]; before=g.save_seq; big.clear(); json.dumps=count
    try: job=g._save_build(str(g.cfg["state_file"]),time.time(),True,False)
    finally: json.dumps=real
    d=dict(big[0][0]); d["save_seq"]=g.save_seq
    check(len(big)==1,f"written out once, not {len(big)} times"); check(g.save_seq==before+1,"the next number")
    check(job[1]==json.dumps(d,separators=(",",":")).encode("utf-8") and json.loads(job[1])["save_seq"]==g.save_seq,f"byte for byte the same (save {g.save_seq})")
g._save_state(force=True); g._save_join(); seq=g.save_seq
h=sg.SpamGuard(dict(g.file_cfg)); check(h.save_seq==seq and h.known.get('Quarry "save_seq":0}')==g.known['Quarry "save_seq":0}'] and len(h.known)==len(g.known),"read back complete, with its number")
sd=g.state_dict; g.state_dict=lambda: {"save_seq":99,**sd()}; job=g._save_build(str(g.cfg["state_file"]),time.time(),True,False)
check(json.loads(job[1])["save_seq"]==g.save_seq and job[1].count(b'"save_seq":%d'%g.save_seq)==1,"an old number in the data doesn't get in the way"); g.state_dict=sd

# a save that fails half way leaves the last good copy, and the next one is complete
m=mock(); g=guard(m); g.poll_once(); g.known["Quarry One"]=[T-9e5,T-60,9]; g._save_state(force=True); g._save_join()
def boom(*a,**k): raise OSError(28,"No space left on device")
for n,fn in enumerate(("fsync","replace"),2):
    g.known[f"Quarry {n}"]=[T-9e5,T-60,9]; before=set(sg.SpamGuard(dict(g.file_cfg)).known); keep=getattr(os,fn); setattr(os,fn,boom)
    try: g._save_state(force=True); g._save_join()
    except OSError: pass
    finally: setattr(os,fn,keep)
    check(set(sg.SpamGuard(dict(g.file_cfg)).known)==before,f"{fn} failed: the last good copy is still there, whole")
    g._save_failed_at=0; g._save_state(force=True); g._save_join(); h=sg.SpamGuard(dict(g.file_cfg)); check(set(h.known)==set(g.known) and h.save_seq==g.save_seq,f"{fn} failed: the next save is complete")

# --- direct messages held
m=mock(); g=guard(m); g.radio={"spreading_factor":8,"bandwidth":62500,"coding_rate":8,"preamble_length":16}; g.refresh_openhop_info=lambda *a,**k: None
g.rule_ids.update({"flood:limit":901,"flood:unscoped":902,"flood:advert":903})
def pkt(ts,rule,ptype=2,hops=20,route=1):
    return {"id":os.urandom(6).hex(),"timestamp":ts,"type":ptype,"route":route,"length":60,"rssi":-100,"snr":2.0,"transmitted":not rule,"is_duplicate":False,
            "packet_hash":os.urandom(8).hex(),"original_path":json.dumps(["A1"]*hops),"payload":"00","drop_reason":f"Policy blocked packet (rule {rule})" if rule else ""}
t0=time.time()-60
check(g.fg_direct_held()=={"held":0,"heard":0,"receipts":0,"by_hops":{}},"nothing yet")
for i,(rule,kind,hops) in enumerate([(901,2,17),(901,2,18),(902,2,33),(901,2,70),(0,2,5),(0,2,6),(901,3,18),(901,8,20),(901,5,20),(901,6,20),(903,4,20),(555,2,20)]): g.fg_observe(pkt(t0+i,rule,kind,hops))
r=g.fg_direct_held(); check(r=={"held":4,"heard":7,"receipts":2,"by_hops":{"16":2,"32":1,"60":1}},f"only direct messages FloodGuard's own rules held: {r}")
tot=sum(v.get("fc",0) for v in g.hist.values()); check(tot==9,f"the total is unchanged: {tot}")
old=str(int((time.time()-3*86400)//3600*3600)); g.hist[old]={"m":0,"c":0,"x":0,"g":0,"a":0.0,"h":{},"fdm":{"16":50},"fdr":9,"kt":{"2":[80,1]}}
check(g.fg_direct_held()==r and g.fg_direct_held(secs=7*86400)["held"]==54,"the last day only, unless asked for more")
g.hist[str(int(time.time()//3600*3600)-5*3600)]={"m":1,"c":0,"x":0,"g":0,"a":0.0,"h":{}}; check(g.fg_direct_held()==r,"hours from an older version have no count and do no harm")
save_now(g); h=sg.SpamGuard(dict(g.file_cfg)); check(h.fg_direct_held()==r,"kept over a restart")
kept=json.dumps([{k:v.get(k) for k in ("fdm","fdr")} for v in g.hist.values()]); check("A1" not in kept,"nothing about the route is in the count")
s=g.fg_status(); check(s["direct_held"]==r and s["guards"]==[],"on the page, and no flood means nothing is covered")
g.fg["limit"]=17; g.fg["guard_direct"]=time.time(); check(g.fg_status()["guards"]==["direct"] and 2 not in g.fg_spared(),"the page says what the rules do")
g.cfg["flood_spare_messages"]=False; check(g.fg_status()["guards"]==[],"not when messages aren't spared at all"); g.cfg["flood_spare_messages"]=True
g.fg["guard_direct"]=time.time()-g.FG_BACKSTOP_SECONDS-1; check(g.fg_status()["guards"]==[] and 2 in g.fg_spared(),"and it ends when the rules do")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
