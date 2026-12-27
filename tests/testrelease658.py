# 6.58.0: messages in any script are compared properly; Messages says what openHop really did with a message;
# "Held" becomes "Stopped, may be real" and only real-looking names land there; three settings on by default;
# scheduled bots on Public (experimental); FloodGuard says how much it held and what it learnt from; the script
# updater checks the build record; a rule from a blank sender is no longer refused. Made-up names only.
import sys, os, time, json, logging, warnings, types
from harness import *
logging.disable(logging.WARNING)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)

# --- text in any script
N=sg.normalise
check(N("Morning all, anyone?")=="morning all anyone","Latin text as before")
check(N("Доброе утро всем")=="доброе утро всем","Cyrillic keeps its letters")
check(N("大家早上好，有人吗？")=="大家早上好 有人吗","Chinese keeps its characters")
check(N("صباح الخير")=="صباح الخير","Arabic keeps its letters")
check(N("Вuy сheap here")=="buy cheap here","look-alike letters inside Latin words are still mapped")
check(N("czy ktoś mnie słyszy").endswith("słyszy"),"letters like ł are kept")
check(N("一二三四五六七八九十")!=N("十九八七六五四三二一"),"two different messages in another script are not the same text")

# --- a blank sender's exemption never sends an empty value
conds=sg.sender_conds("?",negate=True)
check(all(c["value"]!="" for c in conds) and len(conds)==2,"no empty condition for a blank name: %s"%conds)
check(sg.rule_problem({"id":1,"name":"t","enabled":True,"if":{"all":[{"field":"channel_message_body","op":"contains","value":"quarry"}]+conds},"then":{"action":"drop"}}) is None
      ,"and openHop's checks accept it")

# --- a name pattern Python will read differently later is refused, quietly
with warnings.catch_warnings(record=True) as w:
    warnings.simplefilter("always")
    why=sg.name_pattern_problem("[[a-z]]{8}")
check(why and not [x for x in w if issubclass(x.category,FutureWarning)],"refused without a warning: %r"%why)

# --- new defaults, and the experimental bot setting off
D=sg.DEFAULT_CONFIG if hasattr(sg,"DEFAULT_CONFIG") else {}
check(D.get("punct_names") is True and D.get("newcomer_quiet") is True and D.get("renew_holds") is True,"three settings on by default")
check(D.get("bot_broadcasts")=="off","scheduled bots off by default")

# --- what openHop really did
m=mock(); g=guard(m); g.poll_once()
row=lambda **k: dict({"ts":time.time()-60,"packet":"x","sender":"Quarry Ann","text":"morning all","channel":"Public","path":["A1"],"known":True},**k)
C=g._q_classify
check(C(row(openhop_policy_dropped=True,openhop_forwarded=False,openhop_dropped_by="floodguard"))[0]=="notpassed","FloodGuard's hop limit: not passed on, no answer needed")
check(C(row(text="@[Q1] RX | Hops:3 | Path:A1>B2",openhop_policy_dropped=True,openhop_forwarded=False,openhop_dropped_by="rule"))[0]=="stopped","a bot reply on Public stopped by openHop shows as stopped")
check(C(row(openhop_policy_dropped=True,openhop_forwarded=False,openhop_dropped_by="rule",openhop_rule="other"))[0]=="notpassed","one of openHop's own rules: not passed on")
st=C(row(openhop_policy_dropped=True,openhop_forwarded=False,openhop_dropped_by="rule",openhop_rule="hop:A1"))
check(st[0]=="held" and "real person" in st[1],"one of SpamGuard's rules stopping a real-looking person: to review: %s"%(st,))
check(C(row(openhop_policy_dropped=True,openhop_forwarded=True))[0]=="genuine","passed on after all: delivered")
check(C(row())[0]=="genuine","nothing happened: delivered")
# a keyboard-mash name or a name you marked as spam is stopped, not "may be real"
held=dict(caught_by="hop:A1",caught_kind="hop",caught_source="hop")
check(C(row(sender="Q%TD*FSY",known=False,**held))[0]=="stopped","a keyboard-mash name isn't a real person")
g.spam_marked["Quarry Spam"]=[time.time()-3600]
check(C(row(sender="Quarry Spam",**held))[0]=="stopped","nor is a name marked as spam this month")
check(C(row(sender="Quarry Ann",**held))[0]=="held","a real-looking name still asks for an answer")
check("notpassed" in g.Q_STATUSES,"the new status is counted")

# --- scheduled bots on Public
def ev(name,text,ch,ts,path=("A1","B2")):
    return types.SimpleNamespace(sender=name,text=text,norm=sg.normalise(text),channel=ch,ts=ts,path=list(path),reaction=None,local=False,replay=False)
notice="PARISH NOTICE: the quarry bell will be polished on Thursday afternoon"
for mode in ("watch","hold"):
    m=mock(); g=guard(m,bot_broadcasts=mode,public_bots=True,public_bots_log_only=False); g.poll_once()
    t=time.time()-3*86400
    for day in range(3):
        g._note_broadcast(ev("Quarry Bot",notice+str(day),"Public",t+day*86400))
        g._note_broadcast(ev("Quarry Bot",notice+str(day),"#quarrychat",t+day*86400+60))
    tagged=(g.__dict__.get("bot_casts") or {}).get("Quarry Bot",{}).get("tagged")
    check(bool(tagged),"%s: three broadcasts over three days tag it as a bot"%mode)
    holds=[b for b in g.blocks.values() if b.get("source")=="pubbot" and b.get("value")=="Quarry Bot"]
    check(bool(holds)==(mode=="hold"),"%s: its Public posts are held only in hold mode"%mode)
m=mock(); g=guard(m,bot_broadcasts="hold"); g.poll_once()
t=time.time()-3*86400
for day in range(3):
    g._note_broadcast(ev("Quarry Dan","test",  "Public",t+day*86400)); g._note_broadcast(ev("Quarry Dan","test","#quarrytest",t+day*86400+30))
    g._note_broadcast(ev("Quarry Eve","A long notice about the quarry walk on Saturday","Public",t+day*86400))
check(not (g.__dict__.get("bot_casts") or {}).get("Quarry Dan"),"short messages never count")
check(not ((g.__dict__.get("bot_casts") or {}).get("Quarry Eve") or {}).get("tagged"),"posting only on Public isn't broadcasting")
m=mock(); g=guard(m,bot_broadcasts="hold"); g.poll_once(); g.allow_senders.add("Quarry Bot")
for day in range(3):
    g._note_broadcast(ev("Quarry Bot",notice,"Public",t+day*86400)); g._note_broadcast(ev("Quarry Bot",notice,"#quarrychat",t+day*86400+60))
check(not [b for b in g.blocks.values() if b.get("source")=="pubbot"],"a trusted name is tagged but never held")
st=g.state_dict(); check("bot_casts" in st and "Quarry Bot" in st["bot_casts"],"bot tags are kept over a restart")

# --- FloodGuard: a congestion hold says how many packets it held
m=mock(); g=guard(m,floodguard=True,source_holds="on"); g.poll_once(); now=time.time()
g.blocks["ptype:0:A1"]={"kind":"ptype","value":{"ptype":0,"hop":"A1"},"source":"source-auto","created":now-600,"expires":now-1,"hits":0,"reason":"t","id":g._new_id()}
for i in range(7): g.type_events.append((now-300+i,0,"A1",str(i)))
g.type_events.append((now-300,0,"B2","x")); g.type_events.append((now-300,6,"A1","y"))
g._expire_blocks(now)
check(any("ended after holding 7 packets" in n.get("msg","") for n in list(g.activity)[:5]),"the note counts the requests it held, not 0 catches")
fs=g.fg_status(); check("stopped_24h" in fs and "learn_sample" in fs,"FloodGuard says how much it stopped and what it learnt from")
d=g.diagnostics()
check("floodguard_state" in json.dumps(d) and "warning_text" in json.dumps(d),"diagnostics carry FloodGuard's state and what the warnings say")

# --- bot channels in other languages
for c in ("#wetter","#tiempo","#погода","#天気"): check(bool(sg.BOT_CHANNEL_RE.search(c)),"bot channel: "+c)
for c in ("#climate","#protest","#london"): check(not sg.BOT_CHANNEL_RE.search(c),"not a bot channel: "+c)

# --- the script updater's build check
p=os.path.join(TMP,"quarry-release.tar.gz"); open(p,"wb").write(b"made-up release")
import urllib.error
def nf(u): raise urllib.error.HTTPError(u,404,"nf",{},None)
check("no build record" in sg.verify_build(p,"quarry/repo",get=nf),"no record: refused")
check(sg.verify_build(p,"quarry/repo",get=lambda u:{"attestations":[]})!="","an empty record: refused")
upd=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","update.sh")).read()
check("--verify-build" in upd and "6.58.0" in upd,"update.sh checks the build record from 6.58.0 on")
rel=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..",".github","workflows","release.yml")).read()
check("spamguard-v*.tar.gz" in rel,"and the release workflow makes a record for that file")

print(f"{ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
