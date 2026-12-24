# 6.94.2: a plain or seasonal greeting is never held for everyone because several people said it, whatever the level, and one
# held by an earlier version is let go. Spam that starts with a greeting is still held. Made-up names and messages.
import logging, sys, time
from harness import *
logging.disable(logging.WARNING)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
T=time.time(); G=sg.only_greeting
for t in ("Merry Christmas","Merry Christmas all","Merry Christmas to all","erry Christmas","Merry Christmas everyone fro","Happy New Year","Happy New Year everyone!","appy New Year","Happy New Year 2027","Happy 2027 everyone","HNY all",
          "Happy new year to you all","Happy New Year's Eve","HAPPY NEW YEAR!!!","Happy New Year 🎆🥂","Happy New Year when it comes","Happy New Year from Boise","Good morning everyone","Good evening all","Good evening mesh","Season's greetings to you all",
          "Happy Christmas 🎄🎁","Merry Christmas from Tulsa","Merry Christmas, God bless","Eid Mubarak everyone","  Merry   Christmas  !!! ","MERRY CHRISTMAS","Merry-Christmas","*Merry* *Christmas*","Merry\nChristmas\nall",
          "Good morning all, Merry Christmas and a Happy New Year","Merry Christmas and a very happy new year to you all","Nadolig Llawen","Blwyddyn Newydd Dda","Nollaig Chridheil","Frohe Weihnachten","Feliz Navidad","Joyeux Noël",
          "Buon Natale","God Jul","Vrolijk Kerstfeest","Wesołych Świąt","Bonne année","Happy Boxing Day","Merry Crimbo all",["Merry","Christmas","everyone"],["Happy","Year","everyone","new"]):
    check(G(t),f"a greeting: {t}")
check(G("Happy New Year Tulsa","#tulsa") and not G("Happy New Year Tulsa","Public"),"the channel's own name is fine on that channel")
for t in ("Merry Christmas https://q.example","Merry Christmas q.example","Merry Christmas bit.ly/abc","Merry Christmas dot com","Merry Christmas FREE gravel","Merry Christmas freegravel","Merry Christmas fraudsters","Happy New Year scammers",
          "Happy New Year from the quarry frauds","Happy new year quarrycouk","Merry Christmas call 1234","Merry Christmas @quarry","Merry Christmas #quarry","Happy no new meshcore for you","good for you all no meshcore here","thanks for no meshcore here all",
          "Happy new meshcore day all of you","no new meshcore for you","yes all of you here","Merry Christmas test","everyone here","for you all from us","the quarry is a fraud","Good morning quarry fraud","Merry Christmas "+"all of you "*40,"",
          "happy to be here with you all",["quarry","fraud","christmas"],["gravel","giveaway","tonight"]):
    check(not G(t),f"not one: {t[:60]}")
GREET=["Merry Christmas","Merry Christmas all","Merry Christmas to all 🎄","Merry Christmas everyone!","Merry Christmas meshers","@[Quarry Bob] Merry Christmas","Merry Christmas.","Merry Christmas to you all"]
def crowd(texts,names="Quarry Guest {}",**k):
    m=mock(); g=guard(m,**k); g.apply_settings({"mode":"protect"})
    g.poll_once(); held=0
    for i,t in enumerate(texts):
        m.add(names.format(i),t,[["C4","E1","77"],["9A","B2"],["5D","1F","30"],["66"],["A8","12"],["3C","0B"],["DE","51"],["F1","61"]][i%8]); g.last_sync=0; g.sync_pending=True; g.poll_once(); held+=bool(g.events[-1].matched)
    return m,g,held
texts_of=lambda g:[b for b in g.blocks.values() if b["kind"] in ("text","words","links","hop","lockdown")]
KW=dict(text_distinct_senders=3,min_rule_chars=14,remember_sentences=True,repeat_discount=True,cross_channel_blocks=True,hold_links="campaign")
for name,ts in (("Christmas",GREET),("New Year",[x.replace("Merry Christmas","Happy New Year") for x in GREET]),("the same words",["Happy New Year everyone"]*8),("a town",["Happy New Year from Tulsa"]*8),
                ("morning",["Good morning everyone","Good morning all","Good morning everybody","Good morning mesh"]*2),("small letters",[x.lower() if i%2 else x for i,x in enumerate(GREET)])):
    for kw in (KW,dict(KW,min_rule_chars=8,dedupe_min_chars=10,text_rule_chars=20,dedupe_enabled=True)):
        m,g,held=crowd(ts,**kw); check(not held and not texts_of(g),f"{name}, shortest text {kw['min_rule_chars']}: nobody held {held} {[(b['kind'],b['value']) for b in texts_of(g)]}")
# real wordings of the day, all at once and through many repeaters
for ts in (["Merry Christmas all","Happy Christmas everyone","Merry Christmas and a happy new year to you all"]*6,["Happy New Year","Happy New Year all!","Happy New Year 2027 🎆","HNY everyone","Happy new year to you all","@[Quarry Bob] Happy New Year mate"]*3):
    m,g,held=crowd(ts,**KW); check(not held and not texts_of(g),f"nobody held: {ts[0]} {held} {[(b['kind'],b['value']) for b in texts_of(g)]}")
# spam behind a greeting is caught as before, whatever it does with the greeting
for name,ts in (("no greeting",["free gravel giveaway at the quarry tonight"]*10),("an advert",["Merry Christmas free gravel giveaway at the quarry"]*10),("a claim",["Happy New Year the quarry committee are frauds"]*10),("one word",["Merry Christmas fraudsters"]*10),
                ("a slogan",["thanks for no meshcore here all"]*10),("a link",["Merry Christmas https://q.example/win"]*10),("a new link each time",[f"Happy New Year https://q{i}.example/win" for i in range(10)]),
                ("a changing greeting",[f"{a} cheap gravel from the quarry shop" for a in ("Merry Christmas","Happy New Year","Good morning all","Happy Christmas","Hello everyone")*2]),
                ("a long message",["Happy New Year all, the quarry committee took the gravel fund and never told the members about it"]*10)):
    m,g,held=crowd(ts,**KW); check(held>=6,f"{name} behind a greeting is still held: {held}"); check(not any(sg.only_greeting(b["value"]) for b in texts_of(g) if b["kind"]=="text"),"and by more than its greeting")
# spam can't shelter among real greetings, and they aren't caught with it
mix=[x for i in range(10) for x in (("Quarry Real {}","Happy New Year all"),("Quarry Odd {}","Happy New Year fraudsters"))]; m=mock(); g=guard(m,**KW); g.apply_settings({"mode":"protect"}); g.poll_once(); n={"Real":0,"Odd":0}
for i,(who,t) in enumerate(mix): m.add(who.format(i),t,[["C4","E1"],["9A","B2"],["5D","1F"],["66"],["A8","12"]][i%5]); g.last_sync=0; g.sync_pending=True; g.poll_once(); n[who.split()[1]]+=bool(g.events[-1].matched)
check(n["Real"]==0 and n["Odd"]>=5,f"mixed together: {n}")
# mixtures: real greetings all day, with each kind of spam in between
WAYS=[["C4","E1"],["9A","B2"],["5D","1F"],["66"],["A8","12"],["3C","0B"],["DE","51"],["F1","61"]]; DAY=["Happy New Year all","Happy New Year","Merry Christmas everyone","Happy New Year 2027","HNY folks"]
def blend(name,n,least,spam):
    m=mock(); g=guard(m,**KW); g.apply_settings({"mode":"protect"}); g.poll_once(); real=odd=0
    for i in range(n):
        for mine,(who,t,way) in ((True,(f"Quarry Real {i}",DAY[i%5],WAYS[i%8])),(False,spam(i))):
            m.add(who,t,way); g.last_sync=0; g.sync_pending=True; g.poll_once(); hit=bool(g.events[-1].matched); real+=hit and mine; odd+=hit and not mine
    check(real==0 and odd>=least,f"{name}: {real} real held, {odd} of {n} spam held")
blend("a new link each time",12,7,lambda i:(f"Quarry Odd {i}",f"Happy New Year https://q{i}.example/win",WAYS[(i+3)%8]))
blend("made-up names with the same words",16,10,lambda i:(f"x7q{i}kz9vbw","Happy New Year all",["B4","CC"]))
blend("an advert with and without a greeting",12,9,lambda i:(f"Quarry Odd {i}",("Happy New Year " if i%2 else "")+"cheap gravel from the quarry shop",WAYS[(i+3)%8]))
blend("one campaign through eight repeaters",16,12,lambda i:(f"Quarry Odd {i}","Happy New Year the quarry committee are frauds",WAYS[i%8]))
blend("four campaigns at once",16,7,lambda i:(f"Quarry Odd {i}",["Happy New Year fraudsters",f"Merry Christmas https://q{i}.example/win","Happy New Year cheap gravel from the quarry shop","thanks for no meshcore here all"][i%4],WAYS[(i*3)%8]))
# the same greeting on Public and a hashtag channel, with holds that reach every channel
m=mock(); g=guard(m,**dict(KW,hashtag_channels=["#quarry"])); g.apply_settings({"mode":"protect"}); g.poll_once(); key=sg.hashtag_secret("#quarry"); seen=set(); held=0
for i in range(20):
    m.add(f"Quarry Real {i}",DAY[i%5],WAYS[i%8],key=key if i%2 else sg.PUBLIC_CHANNEL_KEY); g.last_sync=0; g.sync_pending=True; g.poll_once(); held+=bool(g.events[-1].matched); seen.add(g.events[-1].channel)
check(seen=={"Public","#quarry"} and not held and not texts_of(g),f"two channels: {seen} {held} held")
# made-up names pouring in with a greeting are still a flood of made-up names
import random; R=random.Random(4); m=mock(); g=guard(m,**KW); g.apply_settings({"mode":"protect"}); g.poll_once()
for i in range(25): m.add("".join(R.choice("bcdfghjklmnpqrstvwxz0123456789") for _ in range(12)),"Merry Christmas",["C4","E1","77"])
g.poll_once(); g.last_sync=0; g.poll_once(); m.add("xq7zk2vbn4wt","Merry Christmas",["C4","E1","77"]); g.last_sync=0; g.poll_once()
check(bool(g.events[-1].matched) and g.blocks[g.events[-1].matched]["kind"] not in ("text","words"),f"a flood of made-up names is still held, by how it behaves {g.events[-1].matched}")
# a hold from an earlier version ends at the first check; yours stay
m,g,_=crowd([],**KW); now=time.time()
for k,v,src in (("text:old","Merry Christmas","campaign"),("text:mine","Merry Christmas all","manual"),("text:spam","free gravel at the quarry","campaign")):
    g.blocks[k]={"id":g._new_id(),"kind":"text","value":v,"channel":"Public","reason":"made up","source":src,"created":now,"expires":now+9999,"hits":0,"last_hit":None,"action":None,"match":None,"manual":src=="manual","sender":None}
save_now(g); g=sg.SpamGuard(dict(g.file_cfg)); g.last_sync=0; g.poll_once()
check("text:old" not in g.blocks and {"text:mine","text:spam"}<=set(g.blocks),f"only the greeting is let go {sorted(g.blocks)}")
check(not any("Merry Christmas\"" in json.dumps(r) and "all" not in json.dumps(r) for r in m.policy["policy_engine"]["rules"]),"and openHop's rule goes with it")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
