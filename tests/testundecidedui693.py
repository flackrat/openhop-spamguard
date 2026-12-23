# 6.93.0: "Leave undecided" and "Clear review queue" in a browser: the third choice, the tag and the filter, answering
# later, the confirmation, asking again, 44px targets, keyboard, axe WCAG 2.1 AA. Made-up data.
import sys, os, asyncio
exec(open("demo_setup.py").read())
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
AXE=open(os.environ.get("AXE_JS", os.path.join(REPO,"tests",".axe","node_modules","axe-core","axe.min.js"))).read()
T=time.time()
ROWS=[{"ts":T-60-i*30,"packet":f"qp{i}","sender":s,"text":t,"path":["C4","9D"],"channel":"Public","random":False,"obfuscated":False,"known":False,"campaign_senders":0,
       "caught_by":"b2","caught_kind":"hop","caught_source":"burst","own":False,"machine":None}
      for i,(s,t) in enumerate([("Quarry Gil","Morning from the ridge, all clear"),("Quarry Hal","Morning from the ridge, all clear"),("Quarry Ida","Anyone selling a mast near the quarry?"),
                                ("Quarry Jon","Testing from the old mill tonight"),("Quarry Kay","Lovely sunset over the lake")])]
g._q_rows=lambda d:(ROWS,"memory")
U="http://127.0.0.1:18171/#/messages"
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(); pg=await (await b.new_context(viewport={"width":1280,"height":900})).new_page()
        errs=[]; pg.on("pageerror",lambda e: errs.append(str(e)))
        said=[]; yes=[True]
        async def dlg(d):
            said.append(d.message); await (d.accept() if yes[0] else d.dismiss())
        pg.on("dialog",lambda d: asyncio.ensure_future(dlg(d)))
        async def go(): await pg.goto(U); await pg.reload(); await pg.wait_for_timeout(1300)
        async def txt(s): return await pg.inner_text(s)
        async def chip(k): await pg.click(f'#qChips [data-q="{k}"]'); await pg.wait_for_timeout(700)
        await go()
        check("To review 5" in (await txt("#qChips")).replace("\n"," ") and "Undecided" not in await txt("#qChips"),f"five wait, and no Undecided filter while there are none ({await txt('#qChips')!r})")
        await pg.click('#qList [data-qi="0"]'); acts=await txt("#qDetail")
        check(all(w in acts for w in ("Spam","Not spam","Leave undecided")),"a third choice beside Spam and Not spam")
        await pg.focus('#qDetail button:has-text("Leave undecided")'); await pg.keyboard.press("Enter"); await pg.wait_for_timeout(1200)
        chips=(await txt("#qChips")).replace("\n"," ")
        check("To review 3" in chips and "Undecided 2" in chips and "Answered 0" in chips,f"by keyboard: it and its copy leave the list and show as Undecided ({chips})")
        check(not said and not g.labels and len(g.undecided)==1,"no question asked, no answer recorded")
        await chip("all"); check("Undecided" in await txt("#qList"),"All still lists it, marked Undecided")
        await chip("undecided"); await pg.click('#qList [data-qi="0"]'); d=await txt("#qDetail")
        check("You left this undecided" in d and "Ask me again" in d and "Not spam" in d and "Leave undecided" not in d,"it can still be answered, or asked about again")
        await pg.click('#qDetail button:has-text("Ask me again")'); await pg.wait_for_timeout(1000)
        check(not g.undecided and "Nothing is undecided" in await txt("#qList"),"Ask me again puts it back")
        await chip("review"); await pg.click('#qList [data-qt="0"]'); await pg.click('#qList [data-qt="1"]')
        check("Leave undecided" in await txt("#qBulk") and "Clear selection" in await txt("#qBulk"),"several can be ticked and left undecided together")
        await pg.click('#qBulk [data-qb="undecided"]'); await pg.wait_for_timeout(1200)
        check(len(g.undecided)==2,"and are")
        yes[0]=False; await pg.click("#qClearAll"); await pg.wait_for_timeout(900)
        check(said and "stay in Messages" in said[-1] and len(g.undecided)==2,f"Clear review queue asks first, and No changes nothing ({said})")
        yes[0]=True; await pg.click("#qClearAll"); await pg.wait_for_timeout(1300)
        chips=(await txt("#qChips")).replace("\n"," ")
        check("To review 0" in chips and "Undecided 5" in chips and "Nothing is waiting" in await txt("#qList"),f"Yes empties it ({chips})")
        check(not g.labels and len(ROWS)==5,"with nothing marked and nothing deleted")
        await chip("undecided"); await pg.click("#qAskAll"); await pg.wait_for_timeout(1200); await chip("review")
        check(not g.undecided and "To review 5" in (await txt("#qChips")).replace("\n"," "),"Ask me again about all brings them back")
        await pg.fill("#qFind","ridge"); await pg.wait_for_timeout(1200)
        check(await pg.query_selector("#qClearAll") is None,"while searching, the button is not offered: it would clear more than is listed")
        await pg.fill("#qFind",""); await pg.wait_for_timeout(1200)
        with g.lock: g.undecided[g._review_key("Public",ROWS[0]["text"])]=T
        for vw in (320,390,1280):
            await pg.set_viewport_size({"width":vw,"height":900}); await go()
            for page in ("review","undecided"):
                await chip(page); await pg.click('#qList [data-qi="0"]')
                check(await pg.evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth+1"),f"no sideways scroll at {vw}px ({page})")
                small=await pg.evaluate("[...document.querySelectorAll('#qBulk button, #qDetail [role=group] button')].filter(e=>e.offsetParent).map(e=>[e.textContent.trim(),Math.round(e.getBoundingClientRect().height)]).filter(x=>x[1]<44)")
                if vw<=390: check(not small,f"buttons are at least 44px tall at {vw}px ({small})")
                for scheme in ("light","dark"):
                    await pg.emulate_media(color_scheme=scheme); await pg.add_script_tag(content=AXE)
                    v=await pg.evaluate("""async()=>(await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}})).violations.map(v=>v.id+':'+v.nodes.length)""")
                    check(not v,f"axe: no WCAG 2.1 AA problems ({page}, {scheme}, {vw}px) {v[:5]}")
        await pg.emulate_media(color_scheme="light"); await pg.set_viewport_size({"width":390,"height":1500}); await go(); await pg.click('#qList [data-qi="0"]')
        if os.environ.get("SHOT"): await pg.screenshot(path=os.environ["SHOT"]+"-phone.png"); await pg.set_viewport_size({"width":1280,"height":900}); await go(); await pg.click('#qList [data-qi="0"]'); await pg.screenshot(path=os.environ["SHOT"]+"-desk.png")
        check(not errs,f"no page errors ({errs[:2]})")
        await b.close()
asyncio.run(main())
print(f"testundecidedui693: {ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
