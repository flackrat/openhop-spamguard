# The incident screen in the browser: a message that belongs to an incident offers it, the screen says what
# happened, why, who, the facts for and against and what each answer does, and an answer asks to be
# confirmed before anything is sent. Made-up data only.
import sys, os, time, asyncio, json
exec(open("demo_setup.py").read())
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
import tempfile
ev=tempfile.mkdtemp(prefix="sg-inui-"); now=time.time(); rows=[]
for i in range(5): rows.append({"type":"msg","ts":now-600-i*20,"sender":f"RND{i}XQZ7","text":"FREE PRIZE claim now at spam.example/win","path":["C4","9D"],"channel":"Public","caught_by":"text:a","caught_kind":"text","caught_source":"text","packet":f"ip{i}"})
rows.append({"type":"msg","ts":now-900,"sender":"Hilltop Hiker","text":"Morning all, clear skies up here","path":["A7","2F"],"channel":"Public","known":True,"packet":"hhpk"})
for i,n in enumerate(("LKAAAQ1","LKBBBQ2")): rows.append({"type":"msg","ts":now-200-i*20,"sender":n,"text":"Lucky draw tonight win big at quarry.example","path":["E1","9D"],"channel":"Public","random":True,"packet":f"ld{i}"})
g.labels["ld0"]="spam"; g.labels["ld1"]="spam"; g.label_at["ld0"]=now; g.label_at["ld1"]=now
for i,n in enumerate(("ZKAAAQ1","ZKBBBQ2")): rows.append({"type":"msg","ts":now-300-i*20,"sender":n,"text":"Cheap gravel at the quarry gate today only","path":["C4","9D"],"channel":"Public","random":True,"packet":f"cg{i}"})
for i,t in enumerate(("Spare tractor tyres for sale at the farm gate","Is the ferry running to the island tomorrow morning","Lost a blue umbrella near the old mill bridge")): rows.append({"type":"msg","ts":now-100-i*20,"sender":"ONEXXQ9","text":t,"path":["F2","9D"],"channel":"Public","random":True,"packet":f"on{i}"})
import collections
class Ev:
    def __init__(s,sender,text): s.sender=sender; s.text=text; s.ts=now
def camp(text,names,hops): return {"senders":set(names),"events":[Ev(n,f"{text} {i}") for i,n in enumerate(names)],"hops":collections.Counter(hops)}
_groups=g.campaign_links({1:camp("Free prize claim",[f"RND{i}XQZ7" for i in range(5)],{"C4":5}),2:camp("Cheap gravel today",["RND1XQZ7","RND2XQZ7","ZKAAAQ1","ZKBBBQ2"],{"C4":4})},full=True)
g._campaign_groups=lambda: _groups   # the running demo recomputes its own campaigns, so fix the answer for this test
with open(os.path.join(ev,time.strftime("%Y-%m-%d")+".jsonl"),"w") as fh: fh.write("".join(json.dumps(r)+"\n" for r in rows))
g.mark_counts["RND0XQZ7"]=[2,1,now-3600]; g.mark_counts["RND1XQZ7"]=[1,0,now-7200]   # earlier answers on two names of the incident
g.file_cfg["evidence_log"]=True; g.file_cfg["evidence_dir"]=ev; g.rebuild_cfg()
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch()
        pg=await b.new_page(viewport={"width":1280,"height":900})
        errs=[]; pg.on("pageerror",lambda e: errs.append(str(e)))
        posts=[]; pg.on("request",lambda r: posts.append((r.url.rsplit("/",1)[-1],r.post_data)) if r.method=="POST" else None)
        await pg.goto("http://127.0.0.1:18171/#/messages?f=all"); await pg.wait_for_timeout(2000)
        await pg.click("#qList [data-qi]:has-text('FREE PRIZE')"); await pg.wait_for_timeout(400)
        det=await pg.text_content("#qDetail")
        check("See the whole incident: 5 messages from 5 names" in det,"the message offers its incident: "+det[:200])
        await pg.click("#qDetail [data-qinc]"); await pg.wait_for_timeout(300)
        t=await pg.text_content("#qDetail")
        check("Your earlier answers on 2 of the names here: 3 spam and 1 not spam, and on one name they disagree" in t,"the incident screen adds up your earlier answers: "+t[:600])
        for need in ("Incident: 5 messages from 5 names","What happened","Why it was flagged","Who is involved","For it being spam","Against","If you answer","never holds anything","5 copies from 5 names"):
            check(need in t,"the incident screen says: "+need)
        check("RND0XQZ7" in t,"names are listed")
        check("Wider campaign" in t and "Select the whole campaign" in t and "belong to it" in t,"it says it belongs to a wider campaign: "+t[t.find("Wider"):t.find("Wider")+160])
        await pg.click("#qDetail [data-qcamp]"); await pg.wait_for_timeout(400)
        ticked=await pg.evaluate("[...document.querySelectorAll('#qList [data-qt]')].filter(x=>x.checked).length")
        check(ticked==2,"selecting the campaign ticks both incidents' lines, not answering: %s"%ticked)
        check(not any(u=="verdict" for u,_ in posts),"nothing sent by selecting")
        await pg.click("#qDetail [data-qinc-ans='spam']"); await pg.wait_for_timeout(500)
        warn=await pg.text_content("#qBulkWarn") if await pg.query_selector("#qBulkWarn") else ""
        check("from 5 names" in warn and "press" in warn.lower(),"an answer for several names asks to be confirmed first: "+warn[:160])
        check(not any(u=="verdict" for u,_ in posts),"nothing was sent before the second press")
        check(not await pg.query_selector("#qDetail [data-qinc-undo]"),"nothing to take back before you have answered")
        await pg.click("#qDetail [data-qinc-back]") if await pg.query_selector("#qDetail [data-qinc-back]") else None
        await pg.wait_for_timeout(300)
        back=await pg.text_content("#qDetail")
        check("Back to the message" not in back and "FREE PRIZE" in back,"back returns to the message")
        # one unknown name with three unrelated messages: still asks, and says they are different
        await pg.click("#qList [data-qi]:has-text('tractor tyres')"); await pg.wait_for_timeout(300)
        await pg.click("#qDetail [data-qinc]"); await pg.wait_for_timeout(300)
        t1=await pg.text_content("#qDetail")
        check("3 different" in t1 and "different messages" in t1,"the incident says how many different messages it holds: "+t1[:160])
        v0=sum(1 for x,_ in posts if x=="verdict")
        await pg.click("#qDetail [data-qinc-ans='spam']"); await pg.wait_for_timeout(500)
        w1=await pg.text_content("#qBulkWarn") if await pg.query_selector("#qBulkWarn") else ""
        check("3 different, from 1 name" in w1 and sum(1 for x,_ in posts if x=="verdict")==v0,"one name with different messages asks first: "+w1[:140])
        # taking back the answers for a whole incident asks twice, then sends one take-back per answered line
        await pg.goto("http://127.0.0.1:18171/#/messages?f=reviewed"); await pg.wait_for_timeout(2000)
        await pg.click("#qList [data-qi]:has-text('Lucky draw')"); await pg.wait_for_timeout(400)
        await pg.click("#qDetail [data-qinc]"); await pg.wait_for_timeout(300)
        u=await pg.query_selector("#qDetail [data-qinc-undo]")
        check(u is not None,"an answered incident offers to take its answers back")
        if u:
            n0=sum(1 for x,d in posts if x=="verdict" and '"none"' in (d or ""))
            await u.click(); await pg.wait_for_timeout(300)
            check("Press again" in (await u.text_content()) and sum(1 for x,d in posts if x=="verdict" and '"none"' in (d or ""))==n0,"the first press only asks")
            uw=await pg.text_content("#qUndoWarn") if await pg.query_selector("#qUndoWarn") else ""
            check("removes your answers on 2 messages from 2 names" in uw and "stay" in uw,"the take-back says what it does: "+uw[:200])
            check("Nothing else is lifted" in uw,"and says when nothing else is lifted: "+uw[:200])
            await u.click(); await pg.wait_for_timeout(1200)
            check(sum(1 for x,d in posts if x=="verdict" and '"none"' in (d or ""))>n0,"the second takes the answers back")
        check(not errs,"no page errors: %s"%errs)
        await b.close()
asyncio.run(main())
print(f"{ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
