# 6.94.0: the Bots filter on People (names you marked and names SpamGuard tagged), Not a bot, and Bot answers that are
# kept over a restart and in a backup. All names and messages are made up.
import json, logging, sys, time
from harness import *
logging.disable(logging.WARNING)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
T=time.time()
def ans(g,v,who,n=1,**k): return g.give_verdict(dict({"verdict":v,"sender":who,"text":f"Quarry report number {n}","packet":f"pq{who}{n}","channel":"Public"},**k))
def bots(g,**k): return {r["name"]:r for r in g.people(dict({"show":"bot","limit":100},**k))["rows"]}
def again(g): save_now(g); return sg.SpamGuard(dict(g.file_cfg))
g=guard(mock()); g.known["Quarry Pete"]=[T-9*86400,T-60,20]
check(bots(g)=={} and g.people({"show":"all"})["counts"]["bot"]==0,"nobody is a bot to begin with")
ans(g,"bot","Quarry Weather")
b=bots(g); check(list(b)==["Quarry Weather"] and b["Quarry Weather"]["bot_kind"]["you"] and not b["Quarry Weather"]["bot_kind"]["auto"],f"a name you marked is listed, as yours ({list(b)})")
# tagged by SpamGuard: both ways it does that
g.cfg["public_bots"]=True; g.cfg["public_bots_log_only"]=True
class E: pass
def ev(sender,text,ts):
    e=E(); e.sender,e.text,e.ts,e.channel,e.reaction=sender,text,ts,"Public",False; return e
for i,w in enumerate(("Alder","Birch","Cedar","Dogwood")): g._note_template_bot(ev("Quarry Greeter",f"Welcome to the quarry mesh {w}, say hello any time",T-300+i*60))
g.bot_casts={"Quarry Almanac":{"ts":[T-2*86400,T-86400,T-60],"path":["A1"],"tagged":T-60},"Quarry Maybe":{"ts":[T-60],"path":None,"tagged":None}}
b=bots(g); check(set(b)=={"Quarry Weather","Quarry Greeter","Quarry Almanac"},f"with the names SpamGuard tagged, and not one it hasn't ({sorted(b)})")
check(b["Quarry Greeter"]["bot_kind"]=={"you":None,"auto":True} and b["Quarry Almanac"]["bot"],"each says who tagged it")
check(not any(x.get("source")=="pubbot" for x in g.blocks.values()),"while bots are only recorded, the tag holds nothing")
c=g.people({"show":"all","limit":100})["counts"]; check(c["bot"]==3 and g.people({"show":"bot"})["total"]==3,"the count matches the rows")
check(set(bots(g,q="almanac"))=={"Quarry Almanac"},"search narrows it")
ans(g,"bot","Quarry Almanac"); k=bots(g)["Quarry Almanac"]["bot_kind"]; check(k["you"] and k["auto"],"both, when you and SpamGuard agree")
check("Quarry Pete" not in bots(g),"an ordinary person is not in it")
# restart
g2=again(g); check(set(bots(g2))==set(bots(g)) and bots(g2)["Quarry Weather"]["bot_kind"]["you"],f"all kept over a restart ({sorted(bots(g2))})")
check(g2.labels.get("pqQuarry Weather1")=="bot","and so is the answer on the message")
row={"ts":T-60,"packet":"pqQuarry Weather1","sender":"Quarry Weather","text":"Quarry report number 1","path":["C4"],"channel":"Public","random":False,"obfuscated":False,"known":False,"campaign_senders":0,
     "caught_by":"b2","caught_kind":"hop","caught_source":"burst","own":False,"machine":None}
g2._q_rows=lambda d:([row],"memory"); check(g2.quarantine({"status":"review"})["counts"]["review"]==0,"so it isn't put to you again")
g2.blocks={k:v for k,v in g2.blocks.items() if v.get("source")!="botmark"}
check("Quarry Weather" in bots(again(g2)),"your mark stays after its week's hold has ended")
# taking it back
g=guard(mock()); ans(g,"bot","Quarry Weather",1); ans(g,"bot","Quarry Weather",2); ans(g,"none","Quarry Weather",1)
check("Quarry Weather" in bots(g),"one of two answers taken back: still marked")
ans(g,"none","Quarry Weather",2); check(not bots(g) and not g.bot_marks,"both taken back: not marked")
ans(g,"bot","Quarry Weather",3); ans(g,"spam","Quarry Weather",3,confirm=True); check(not bots(g),"changed to another answer: not marked")
g=guard(mock()); ans(g,"bot","Quarry Weather"); held=lambda: [k for k,x in g.blocks.items() if x.get("source")=="botmark"]; was=len(held())
r=g.action("not_bot",{"name":"Quarry Weather"}); check(was==1 and not held() and not bots(g) and "bot" not in g.labels.values() and "hold" in r["message"],f"Not a bot takes back the mark, its answer and its hold ({r})")
for bad in ("Quarry Weather","",None):
    try: g.action("not_bot",{"name":bad}); check(False,"a name that isn't marked is refused")
    except ValueError: check(True,"")
g.block_other=g._add_block("x1","burst","Quarry Mill","made-up hold","machine",channel="Public",ttl=3600,from_ts=T); ans(g,"bot","Quarry Mill"); g.action("not_bot",{"name":"Quarry Mill"})
check("x1" in g.blocks,"another hold on the name is left alone")
ans(g,"bot","Quarry Fern"); g.action("forget_known",{"name":"Quarry Fern"}); check(not bots(g),"forgetting the name forgets the mark")
# trust, age, limits
g=guard(mock()); g.bot_auto={"Quarry Greeter":T,"Quarry Old":T-8*86400}
check(set(bots(g))=={"Quarry Greeter"},"SpamGuard's own tag ends a week after the name stops")
g.allow_senders.add("Quarry Greeter"); check(not bots(g),"and when you trust the name")
for i in range(g.BOT_MARKS_KEEP+20): g._bot_label(f"Quarry N{i}",f"k{i}","bot")
check(len(g.bot_marks)==g.BOT_MARKS_KEEP and f"Quarry N{i}" in g.bot_marks,"the list is limited, newest kept")
for i in range(60): g._bot_label("Quarry N999",f"k{i}","bot")
check(len(g.bot_marks["Quarry N999"]["k"])==g.BOT_MARK_KEYS,"so are the messages kept with a name")
# a bot isn't called a spammer, unless something else says it is one
g=guard(mock()); ans(g,"bot","Quarry Weather"); day=str(int(T//3600*3600)); g.held_names["Quarry Weather"]={day:[4,3]}
blocks=json.dumps(g.blocks,sort_keys=True,default=str); r=bots(g)["Quarry Weather"]; words=lambda r: json.dumps([r["why"],r["stage"],r["warmth"]])
check(r["standing"]=="held" and r["why"].startswith("Held as a bot, not for spam: you marked it") and "3 of 4" in r["why"] and "not for spam" in r["stage"]["meaning"],f"held only for being a bot: it says so ({r['why']})")
check(r["warmth"]["text"]=="Held as a bot" and r["warmth"]["level"]=="yellow" and "sending spam" not in words(r),f"and the bar doesn't say Probably spam ({r['warmth']})")
check(any("marked as a bot" in f for d in r["dims"] for f in d["facts"]),"your answer is on record")
c=g.people({"show":"all"})["counts"]; check(c["held"]==1 and c["worth"]==0,"still under Held, no longer under Worth a look")
check(json.dumps(g.blocks,sort_keys=True,default=str)==blocks,"nothing about the hold itself changed")
g.blocks.clear(); r=bots(g)["Quarry Weather"]; check(r["standing"]=="held" and "not for spam" in r["why"],"the same in the days after its hold has ended")
g.blocks.clear(); g.mark_counts["Quarry Weather"]=[1,0,T]; r=bots(g)["Quarry Weather"]; check(r["why"].startswith("Held for sending spam") and "text" not in r["warmth"],"once you mark it as spam too, it says spam")
g.mark_counts.clear(); g._add_block("x2","repeat",["w"],"made-up hold","repeat",channel="Public",ttl=3600,from_ts=T); g.blocks["x2"]["who"]="Quarry Weather"
check(bots(g)["Quarry Weather"]["why"].startswith("Held for sending spam"),"or once it is held for something else as well")
g=guard(mock()); g.bot_auto["Quarry Greeter"]=T; g._add_block("pubbot:x","burst","Quarry Greeter","made-up hold","pubbot",channel="Public",ttl=86400,from_ts=T)
r=bots(g)["Quarry Greeter"]; check("SpamGuard tagged it as a bot" in r["why"] and "trust the name" in r["stage"]["meaning"],f"one SpamGuard tagged says that instead ({r['why']})")
g=guard(mock()); g._add_block("b9","burst","Quarry Sly","made-up hold","burst",channel="Public",ttl=86400,from_ts=T)
st,why=g.standing("Quarry Sly"); w=g.warmth("Quarry Sly",st); check(st=="held" and why.startswith("Held for sending spam") and w["level"]=="red" and "text" not in w,"a name held for spam reads as before")
# from an older version: names still held are picked up; anything damaged is ignored
g=guard(mock()); ans(g,"bot","Quarry Weather"); st=g.state_dict(); f=g.file_cfg["state_file"]
import itertools
SEQ=itertools.count(10**6,10**6)
def load(st):
    save_now(g)
    import gzip, os
    gz=f+".gz" if os.path.exists(f+".gz") else f
    data=json.dumps(dict(st,save_seq=next(SEQ)),default=str).encode()   # the newest save, so it is the one read
    with open(gz,"wb") as fh: fh.write(gzip.compress(data) if gz!=f else data)
    return sg.SpamGuard(dict(g.file_cfg))
old=dict(st); old.pop("bot_marks"); old.pop("bot_auto"); o=load(old)
check("Quarry Weather" in bots(o) and o.bot_marks["Quarry Weather"]["k"]==[],"updating from an older version picks up bots still held")
o.action("not_bot",{"name":"Quarry Weather"}); check(not bots(o),"which can be taken back too")
o=load(dict(st,bot_marks={"a":1,"b":{"t":"x"},"c":{"t":T,"k":5},"Quarry Ok":{"t":T}},bot_auto={"d":"x"})); check(set(bots(o))=={"Quarry Ok"},f"damaged entries are ignored ({sorted(bots(o))})")
# backup
h=guard(mock()); h.import_backup(g.export_backup()); check("bot" in h.labels.values(),"a backup puts Bot answers back")
g.reset_all(); check(not g.bot_marks and not g.bot_auto,"a full reset clears it")
print(f"testbots694: {ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
