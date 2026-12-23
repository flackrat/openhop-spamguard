# 6.94.0: the Bots filter on People in a browser: the chip and its count, the tags that say who marked it, Not a bot,
# the empty list, no sideways scroll, 44px targets, axe WCAG 2.1 AA. Made-up data.
import sys, os, asyncio
exec(open("demo_setup.py").read().replace("18171","18194"))
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
AXE=open(os.environ.get("AXE_JS", os.path.join(REPO,"tests",".axe","node_modules","axe-core","axe.min.js"))).read()
T=time.time()
g.known["Quarry Pete"]=[T-9*86400,T-60,20]; g.known["Quarry Greeter"]=[T-9*86400,T-90,20]
g.bot_marks={}; g.bot_casts={}; g.bot_auto={"Quarry Greeter":T-90}
g.give_verdict({"verdict":"bot","sender":"Quarry Weather","text":"Quarry report for today","packet":"pq1","channel":"Public"})
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(); pg=await (await b.new_context(viewport={"width":1280,"height":900})).new_page()
        errs=[]; pg.on("pageerror",lambda e: errs.append(str(e)))
        async def go(): await pg.goto("http://127.0.0.1:18194/#/people"); await pg.reload(); await pg.wait_for_timeout(2300)
        await go(); chip=pg.locator('#pplChips > button[data-ps=bot]')
        check(" ".join((await chip.inner_text()).split())=="Bots 2","Bots is a filter of its own, with a count")
        await chip.focus(); await pg.keyboard.press("Enter"); await pg.wait_for_timeout(1200)
        names=[await x.get_attribute("data-pn") for x in await pg.locator("#pplList details[data-pn]").all()]
        check(sorted(names)==["Quarry Greeter","Quarry Weather"],f"by keyboard: it lists both ({names})")
        t=await pg.inner_text("#pplList"); check("Marked as a bot by you" in t and "Looks like a bot" in t,"each tagged with who marked it")
        check("Held as a bot" in t and "Probably spam" not in t and "sending spam" not in t,"and a bot isn't called a spammer")
        await go(); check(await chip.get_attribute("aria-pressed")=="true","the choice is remembered")
        for vw in (320,390,1280):
            await pg.set_viewport_size({"width":vw,"height":900}); await go()
            for n in names: await pg.locator(f'#pplList details[data-pn="{n}"]').evaluate("e=>e.open=true")
            await pg.wait_for_timeout(300)
            check(await pg.evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth+1"),f"no sideways scroll at {vw}px")
            if vw<=390:
                h=(await pg.locator('button[data-p="/not_bot"]').bounding_box())["height"]; check(h>=44,f"Not a bot is at least 44px tall at {vw}px ({h})")
            for scheme in ("light","dark"):
                await pg.emulate_media(color_scheme=scheme); await pg.add_script_tag(content=AXE)
                v=await pg.evaluate("""async()=>(await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}})).violations.map(v=>v.id+':'+v.nodes.length)""")
                check(not v,f"axe: no WCAG 2.1 AA problems ({scheme}, {vw}px) {v[:5]}")
        await pg.emulate_media(color_scheme="light")
        if os.environ.get("SHOT"): await pg.screenshot(path=os.environ["SHOT"])
        await pg.locator('#pplList details[data-pn="Quarry Weather"]').evaluate("e=>e.open=true"); await pg.click('button[data-p="/not_bot"]'); await pg.wait_for_timeout(1800)
        check(not g.bot_marks and "bot" not in g.labels.values(),"Not a bot takes your mark back")
        g.bot_auto.clear(); await go(); check("No name is marked as a bot" in await pg.inner_text("#pplList"),"an empty list says so")
        check(not errs,f"no page errors ({errs[:2]})")
        await b.close()
asyncio.run(main())
print(f"testbotsui694: {ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
