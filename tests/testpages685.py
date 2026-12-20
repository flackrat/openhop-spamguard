# 6.85.0: the FloodGuard status strip and cards, the Channels tiles, the workload card: layout at three widths, both
# themes, reduced motion, keyboard, and tiles giving the same list as the existing filter. Made-up channels.
import sys, os, asyncio, random
exec(open("demo_setup.py").read())
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
now=time.time()
spec=[("Public",600),("#ping",150),("#bot",120),("#ridgeline",50),(None,30),("#weather",25),("#quarrychat",10),("#valleynet",2)]
for i,(name,avg) in enumerate(spec):
    days={time.strftime("%Y-%m-%d",time.localtime(now-d*86400)):[avg,max(1,avg//8),[]] for d in range(10)}
    g.chan_heard[f"n:{name}" if name else "h:e0"]={"name":name,"hash":0xE0 if not name else i,"first":now-9*86400,"last":now-60*(i+1),"days":days}
g._chh_cache=None
g._obs("you","fine_mark","Qwork Qone","Public","x")
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch()
        for scheme in ("light","dark"):
            for w in (375,768,1280):
                ctx=await b.new_context(viewport={"width":w,"height":900},color_scheme=scheme); pg=await ctx.new_page()
                errs=[]; pg.on("pageerror",lambda e: errs.append(str(e)))
                await pg.goto("http://127.0.0.1:18171/#/floodguard"); await pg.wait_for_timeout(1800)
                if await pg.locator(".fg-strip").count():
                    box=await pg.eval_on_selector(".fg-strip","e=>{const r=e.getBoundingClientRect();return [r.width,innerWidth]}")
                    check(box[0]<=box[1]+1,f"{scheme} {w}: status strip fits")
                    check(await pg.locator(".fg-c").count()==3,f"{scheme} {w}: three cards")
                    cw=await pg.eval_on_selector_all(".fg-c","els=>els.map(e=>e.getBoundingClientRect().width)")
                    check(all(x>=150 for x in cw),f"{scheme} {w}: cards not squeezed {cw}")
                    check(await pg.get_attribute(".fg-bar","role")=="img" and "percent" in (await pg.get_attribute(".fg-bar","aria-label") or ""),f"{scheme} {w}: gauge has a text label")
                check(await pg.evaluate("document.documentElement.scrollWidth<=innerWidth"),f"{scheme} {w}: FloodGuard no sideways scroll")
                await pg.goto("http://127.0.0.1:18171/#/channels"); await pg.wait_for_timeout(1800)
                tiles=await pg.locator(".ch-tile").count(); check(tiles==4,f"{scheme} {w}: four tiles ({tiles})")
                tw=await pg.eval_on_selector_all(".ch-tile","els=>els.map(e=>e.getBoundingClientRect().width)"); check(all(x>=120 for x in tw),f"{scheme} {w}: tiles not squeezed {tw}")
                check(await pg.evaluate("document.documentElement.scrollWidth<=innerWidth"),f"{scheme} {w}: Channels no sideways scroll")
                check(not errs,"no page errors "+str(errs[:1]))
                await ctx.close()
        # tile equals the existing filter, keyboard works, selection is shown
        pg=await (await b.new_context(viewport={"width":1000,"height":1000})).new_page()
        await pg.goto("http://127.0.0.1:18171/#/channels"); await pg.wait_for_timeout(1800)
        await pg.select_option("#chTop","all"); await pg.wait_for_timeout(200)
        await pg.select_option("#chKind","found"); await pg.wait_for_timeout(200)
        viaselect=await pg.eval_on_selector_all("#chHeard .ch-main b","e=>e.map(x=>x.textContent)")
        await pg.select_option("#chKind","all"); await pg.wait_for_timeout(200)
        await pg.focus('[data-chtile="found"]'); await pg.keyboard.press("Enter"); await pg.wait_for_timeout(300)
        viatile=await pg.eval_on_selector_all("#chHeard .ch-main b","e=>e.map(x=>x.textContent)")
        check(viaselect==viatile and len(viatile)>0,f"a tile gives the same list as the filter ({len(viaselect)} v {len(viatile)})")
        check(await pg.get_attribute('[data-chtile="found"]',"aria-pressed")=="true","the chosen tile is marked pressed")
        await pg.click('[data-chtile="found"]'); await pg.wait_for_timeout(300)
        check(await pg.get_attribute('[data-chtile="found"]',"aria-pressed")=="false" and await pg.input_value("#chKind")=="all","pressing again clears it")
        await pg.click('[data-chtile="unnamed"]'); await pg.wait_for_timeout(300)
        check(any(x.startswith("Unnamed channel") for x in await pg.eval_on_selector_all("#chHeard .ch-main b","e=>e.map(x=>x.textContent)")),"the Unnamed tile shows unnamed channels")
        # reduced motion: nothing animates
        ctx=await b.new_context(viewport={"width":1000,"height":900},reduced_motion="reduce"); pg=await ctx.new_page()
        await pg.goto("http://127.0.0.1:18171/#/channels"); await pg.wait_for_timeout(1500)
        an=await pg.eval_on_selector(".ch-tiles","e=>getComputedStyle(e).animationName"); check(an=="none",f"reduced motion: tiles do not animate ({an})")
        await pg.goto("http://127.0.0.1:18171/#/floodguard"); await pg.wait_for_timeout(1500)
        if await pg.locator(".fg-strip").count():
            an=await pg.eval_on_selector(".fg-strip","e=>getComputedStyle(e).animationName"); bn=await pg.eval_on_selector(".fg-bar i","e=>getComputedStyle(e).animationName")
            check(an=="none" and bn=="none",f"reduced motion: strip and gauge do not animate ({an}, {bn})")
        # workload card
        pg=await (await b.new_context(viewport={"width":1000,"height":900})).new_page()
        await pg.goto("http://127.0.0.1:18171/#/overview"); await pg.wait_for_timeout(2500)
        r=await pg.evaluate("fetch('/metrics',{method:'POST',headers:{'Content-Type':'application/json'},body:'{\"days\":7}'}).then(r=>r.json())")
        check("review_volume" in r and "corrections_per_1000_reviewed" in r and "first_time_marks" in r,"the workload figures include review volume and first-time marks")
        # 6.86: the live panel has three periods and asks for the one chosen
        await pg.evaluate("document.querySelector('#workSec').hidden=false")
        asked=[]; pg.on("request",lambda r: asked.append(r.post_data) if r.url.endswith("/metrics") and r.method=="POST" else None)
        await pg.evaluate("document.querySelector('#workSpan [data-d=\"30\"]').click()"); await pg.wait_for_timeout(1200)
        check(any(a and '"days":30' in a for a in asked),"choosing 30 days asks for 30 days")
        check(await pg.get_attribute('#workSpan [data-d="30"]',"aria-pressed")=="true","the chosen period is marked pressed")
        check(await pg.locator("#workHour b").count()==3,"this-hour figures are shown")
        # 6.86: a slow older answer never replaces a newer one, and the period buttons work from the keyboard
        pg2=await (await b.new_context(viewport={"width":1000,"height":900})).new_page()
        async def slow(route):
            body=route.request.post_data or ""
            if '"days":7' in body: await asyncio.sleep(2.5)
            await route.continue_()
        await pg2.route("**/metrics",slow)
        await pg2.goto("http://127.0.0.1:18171/#/overview"); await pg2.wait_for_timeout(500)
        await pg2.evaluate("document.querySelector('#workSec').hidden=false; document.querySelector('#workSpan [data-d=\"7\"]').click()")
        await pg2.wait_for_timeout(200)
        await pg2.evaluate("document.querySelector('#workSpan [data-d=\"30\"]').click()")
        await pg2.wait_for_timeout(4000)
        note=await pg2.inner_text("#workNote")
        check(" 30 days" in note and " 7 days" not in note,"the 30 day answer stays on screen when the slower 7 day one arrives later")
        await pg2.evaluate("document.body.classList.add('advanced'); document.querySelector('#workSec').hidden=false")
        await pg2.focus('#workSpan [data-d="1"]'); await pg2.keyboard.press("Enter"); await pg2.wait_for_timeout(1500)
        check(await pg2.get_attribute('#workSpan [data-d="1"]',"aria-pressed")=="true","a period can be chosen with the keyboard")
        await b.close()
asyncio.run(main())
print(f"{ok} passed, {fail} failed")
