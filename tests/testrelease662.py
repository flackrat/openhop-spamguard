# 6.62.0: more look-alike characters are folded, and short messages from one name that repeat with a small change
# are counted as repeats. Made-up names and text only.
import time, logging
from harness import *
logging.disable(logging.CRITICAL)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)

plain="Quarry Walker says the slate yard is closed and nobody should drive up there today"
check(sg.VERSION=="6.95.0","version %s"%sg.VERSION)

# --- raised digits, small capitals and symbol look-alikes fold to the plain message
for v,why in (("¹Quarry Walker says the ²slate yard is closed and nobody should drive up there today","raised digits"),
              ("Qᴜᴀʀʀʏ Walker says the slate yard is closed and nobody should drive up there today","small capitals"),
              ("Quarry Walker says the sl∆te yard is closed and nobody should drive up there today","symbol for a letter")):
    check(sg.normalise(v)==sg.normalise(plain),"%s: %r"%(why,sg.normalise(v)))

# --- ordinary text with these characters is only lightly touched
check(sg.normalise("tower is 3m² tall")==sg.normalise("tower is 3m tall"),"a raised digit is dropped, nothing else changes")
check(sg.normalise("Quarry Walker, 73 all")==sg.normalise("quarry walker 73 all"),"plain text unchanged")

# --- a short greeting from one name with one changing word is now a repeat (seven words)
m=mock(); g=guard(m,floodguard=False,known_min_msgs=3,known_min_minutes=60); g.apply_settings({"mode":"protect"}); g.last_sync=0; g.sync_pending=True; g.poll_once()
words=["Pixel","Sausage","Wren","Biscuit","Kestrel","Nomad","Pylon","Ferret"]
stopped=0
for i,w in enumerate(words*3):
    line="Hello %s%d, welcome aboard! from Slate Yard Relay"%(w,i)
    t=time.time()-7000+i*250
    stopped+=m.decide("Quincy Slate",line,["C1","D2"])=="drop"
    m.packets.append({"id":len(m.packets)+1,"timestamp":t,"type":5,"payload":enc("Quincy Slate",line,sent=t),"packet_hash":os.urandom(8).hex(),"original_path":json.dumps(["C1","D2"])})
    g.last_sync=0; g.sync_pending=True; g.poll_once()
check(stopped>=10,"the short template is stopped most of the time: %d of 24"%stopped)

# --- ordinary chat from a regular is not held by it
m2=mock(); g2=guard(m2,floodguard=False,known_min_msgs=3,known_min_minutes=60); g2.apply_settings({"mode":"protect"}); g2.last_sync=0; g2.sync_pending=True; g2.poll_once()
held=0
chat=["morning all from the hill","anyone about on the north side","signal report please from the valley","thanks for the relay earlier","back home now 73 all","is the slate yard repeater up today"]
for i in range(18):
    t=time.time()-6000+i*300
    line=chat[i%len(chat)]+" %d"%i
    held+=m2.decide("Quarry Moor",line,["4C","D2"])=="drop"
    m2.packets.append({"id":len(m2.packets)+1,"timestamp":t,"type":5,"payload":enc("Quarry Moor",line,sent=t),"packet_hash":os.urandom(8).hex(),"original_path":json.dumps(["4C","D2"])})
    g2.last_sync=0; g2.sync_pending=True; g2.poll_once()
check(held==0,"ordinary chat is not held: %d"%held)


# --- FloodGuard 1.7.3: an hour only partly split by reason counts its remainder as unknown, never as the busy limit
class Ev:
    def __init__(self): self.rows=[]
    def add(self,r): self.rows.append(dict(r))
    def flush(self,*a,**k): pass
now=time.time(); h=int(now//3600)*3600
gf=guard(mock(),floodguard=True); gf.poll_once(); gf.evidence=Ev()
level=float(gf.cfg.get("flood_busy_percent") or 15)
gf.fg.update(limit=12,since=now-3*86400)
gf.hist.clear()
gf.hist[str(h-4*3600)]={"m":50,"bz":level+1,"fc":10,"fcl":4,"fcu":3}      # partly split: 3 left over
gf.hist[str(h-3*3600)]={"m":50,"bz":level+1,"fc":6}                         # not split at all: 6 unknown
gf.hist[str(h-2*3600)]={"m":50,"bz":level+1,"fc":5,"fcl":3,"fca":2}        # fully split: nothing unknown
gf.hist[str(h-1*3600)]={"m":50,"bz":level+1,"fc":2,"fcl":3}                # more split than total: never below zero
gf.hist[str(h-5*3600)]={"m":50,"bz":max(0,level-5),"fc":9}                 # a quiet hour is not counted at all
gf.fg_long_watch(now)
ev=[x for x in gf.evidence.rows if x.get("event")=="check"]
check(bool(ev),"the watch wrote a record")
if ev:
    r=ev[0]
    check(r.get("stopped_in_freed_hours")==10,"busy-limit stops add up: %s"%r.get("stopped_in_freed_hours"))
    check(r.get("stopped_in_freed_hours_other_limits")==5,"other-limit stops add up: %s"%r.get("stopped_in_freed_hours_other_limits"))
    check(r.get("stopped_in_freed_hours_unknown")==9,"the unsplit remainder is called unknown (3 + 6): %s"%r.get("stopped_in_freed_hours_unknown"))
check(sg.FLOODGUARD_VERSION=="1.10.0","FloodGuard version %s"%sg.FLOODGUARD_VERSION)


# --- Taking answers back: the whole round trip across restarts, a take-back that only half works, and the per-install salt
import gzip, stat
def body(r,v): return dict({k:r[k] for k in ("sender","text","path","packet","channel","matched","status")},verdict=v)
def restart(g0):
    g1=sg.SpamGuard(dict(g0.file_cfg)); g1.rebuild_cfg(); return g1
def manual_text_blocks(g0): return [k for k,b in g0.blocks.items() if b.get("source")=="manual" and b["kind"]=="text"]

# one answer that made a block, another that trusted a name; restart; preview; take both back; restart; nothing left
m=mock()
for i in range(6): m.add(rname(),"FREE PRIZE claim now at the usual place today",["C4","9D","E1"],ago=60-i)
ge=guard(m); ge.poll_once(); ge.last_sync=0; ge.sync_pending=True; ge.poll_once()
for i in range(4): m.add(rname(),"FREE PRIZE claim now at the usual place today",["C4","9D","E1"])
ge.poll_once(); ge.cfg["review_missed"]=True
qe=ge.quarantine({"status":"review"}); rs=[x for x in qe["rows"] if x["status"]=="letthrough"]
check(bool(rs),"there is a missed message to answer")
r1=rs[0]
ge.give_verdict(body(r1,"spam"))
ge.held.append({"ts":time.time(),"sender":"Trail Runner 7","text":"anyone about on the ridge","path":"C4>2F","why":"test","matched":None,"packet":"pk-held-e2e"})
held_msg={"verdict":"not_spam","sender":"Trail Runner 7","text":"anyone about on the ridge","path":"C4>2F","packet":"pk-held-e2e","status":"held"}
ge.give_verdict(held_msg)
check(len(manual_text_blocks(ge))==1 and "Trail Runner 7" in ge.allow_senders,"the answers made a block and a trust")
ge._save_state(force=True)
g2=restart(ge)
check(len(manual_text_blocks(g2))==1 and "Trail Runner 7" in g2.allow_senders,"both are still there after a restart")
check(len(g2.verdict_done)==2,"and so is the record of what each answer did: %d"%len(g2.verdict_done))
v1=g2._undo_view({"packet":r1["packet"],"sender":r1["sender"],"text":r1["text"]},"spam")
v2=g2._undo_view({"packet":"pk-held-e2e","sender":"Trail Runner 7","text":"anyone about on the ridge"},"not_spam")
check(bool(v1 and v1["lift"]) and bool(v2 and v2["trust"]=="Trail Runner 7"),"the preview says what each take-back would lift: %s %s"%(v1,v2))
check(len(manual_text_blocks(g2))==1 and "Trail Runner 7" in g2.allow_senders,"looking at the preview changes nothing")
o1=g2.give_verdict(body(r1,"none")); o2=g2.give_verdict(dict(held_msg,verdict="none"))
check(o1["ok"] and o2["ok"] and not manual_text_blocks(g2) and "Trail Runner 7" not in g2.allow_senders,"taking both back removes the block and the trust")
check(not g2.verdict_done,"and the record: %s"%g2.verdict_done)
g2._save_state(force=True)
g3=restart(g2)
check(not manual_text_blocks(g3) and "Trail Runner 7" not in g3.allow_senders and not g3.verdict_done and not [b for b in g3.blocks.values() if b.get("answer")],"after another restart nothing is left over")

# a take-back that only half works: the part that failed stays on record and the retry finishes it
def seeded(nm):
    gm=guard(mock()); t=time.time()
    gm._add_block("blk-"+nm,"text","made up words about "+nm,"made up","manual",ttl=3600)
    gm.allow_senders.add("Quarry "+nm)
    k=gm._undo_key("pk-"+nm,"Quarry "+nm,"made up words about "+nm)
    gm._undo_remember(k,{"block":"blk-"+nm,"let_in":"Quarry "+nm},"blk-"+nm)
    return gm,k,{"verdict":"none","sender":"Quarry "+nm,"text":"made up words about "+nm,"packet":"pk-"+nm,"status":"letthrough","channel":"Public"}
for nm,failing,gone,left in (("Ann","unallow_sender","block","let_in"),("Bob","unblock","let_in","block")):
    gm,k,req=seeded(nm); orig=gm.action; calls=[0]
    def flaky(op,b,orig=orig,calls=calls,failing=failing):
        if op==failing and calls[0]==0: calls[0]+=1; raise RuntimeError("made-up failure")
        return orig(op,b)
    gm.action=flaky
    out=gm.give_verdict(req)
    check(out.get("ok") is False and out.get("partial") is True,"%s: a half-done take-back says so: %s"%(nm,out))
    check(list(gm.verdict_done.get(k,{}))==["t",left] or set(gm.verdict_done.get(k,{}))=={"t",left},"%s: only what failed is kept on record: %s"%(nm,gm.verdict_done.get(k)))
    if gone=="block": check("blk-"+nm not in gm.blocks and "Quarry "+nm in gm.allow_senders,"%s: the block went, the trust stayed"%nm)
    else: check("blk-"+nm in gm.blocks and "Quarry "+nm not in gm.allow_senders,"%s: the trust went, the block stayed"%nm)
    gm._save_state(force=True); gr=restart(gm)
    check(set(gr.verdict_done.get(k,{}))=={"t",left},"%s: the unfinished part survives a restart"%nm)
    gr.action=gr.action
    out=gr.give_verdict(req)
    check(out.get("ok") is True and "blk-"+nm not in gr.blocks and "Quarry "+nm not in gr.allow_senders and k not in gr.verdict_done,"%s: trying again finishes it: %s"%(nm,out))

# the per-install salt
ga=guard(mock()); gb=guard(mock())
ka=ga._undo_key("pkt-quarry-0002","Quarry Walker","a made-up line"); kb=gb._undo_key("pkt-quarry-0002","Quarry Walker","a made-up line")
legacy=ga._undo_key_legacy("pkt-quarry-0002","Quarry Walker","a made-up line")
check(ka!=kb and ka!=legacy and kb!=legacy,"two installs (and the old unsalted key) give different keys for the same message")
check(len(ka)==16 and ka.startswith("u") and "line" not in ka,"the key is still a short hash: %s"%ka)
sp=os.path.splitext(ga.cfg["state_file"])[0]+".undo-salt"
check(os.path.exists(sp) and stat.S_IMODE(os.stat(sp).st_mode)==0o600,"the salt is in its own file, readable by SpamGuard only")
salt_hex=open(sp).read().strip()
ga._add_block("blk-salt","text","made up line","made up","manual",ttl=3600)
ga._undo_remember(ka,{"block":"blk-salt"},"blk-salt"); ga._save_state(force=True)
raw=gzip.decompress(open(ga.cfg["state_file"]+".gz","rb").read())
check(salt_hex.encode() not in raw and b"made-up line" not in raw,"the salt and the text are not in the saved state")
gc=restart(ga)
check(gc._undo_key("pkt-quarry-0002","Quarry Walker","a made-up line")==ka and gc._undo_did(ka).get("block")=="blk-salt","the same install gives the same key after a restart")
# answers given before the update are kept under the old key: still found, and taken back, for as long as they last
go=guard(mock()); t=time.time()
go._add_block("blk-old","text","made up older line","made up","manual",ttl=3600)
lk=go._undo_key_legacy("pk-old","Quarry Old","made up older line"); go.verdict_done[lk]={"block":"blk-old","t":t-3*86400}
check(go._undo_key("pk-old","Quarry Old","made up older line")!=lk,"the new key differs from the old one")
check(go._undo_did(go._undo_key("pk-old","Quarry Old","made up older line"),lk).get("block")=="blk-old","an answer from before the update is still found")
out=go.give_verdict({"verdict":"none","sender":"Quarry Old","text":"made up older line","packet":"pk-old","status":"letthrough","channel":"Public"})
check(out["ok"] and "blk-old" not in go.blocks and lk not in go.verdict_done,"and taking it back works")
go._add_block("blk-old2","text","made up older line two","made up","manual",ttl=3600); go.blocks["blk-old2"]["answer"]=go._undo_key_legacy("pk-old2","Quarry Old","made up older line two")
check(go._undo_did(go._undo_key("pk-old2","Quarry Old","made up older line two"),go._undo_key_legacy("pk-old2","Quarry Old","made up older line two")).get("block")=="blk-old2","a block stamped with the old key is found too")

print("testrelease662: %d ok, %d failed"%(ok,fail))
sys.exit(1 if fail else 0)
