# 6.91.0: the LinkGuard page, in a browser: the tab exists only while it is on, the page says what it is, adding and
# removing your own hosts works, findings show, no sideways scroll, 44px targets, keyboard, axe WCAG 2.1 AA. Made-up data.
import sys, os, asyncio
exec(open("demo_setup.py").read())
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
AXE=open(os.environ.get("AXE_JS", os.path.join(REPO,"tests",".axe","node_modules","axe-core","axe.min.js"))).read()
U="http://127.0.0.1:18171/#/"
TABS="""()=>{const e=document.getElementById('subTabs'); return e.hidden?[]:[...e.querySelectorAll('a')].map(a=>a.textContent.trim())}"""
async def go(pg,page):
    await pg.goto(U+"overview"); await pg.evaluate("localStorage.setItem('sgadv','1')")
    await pg.goto(U+page); await pg.reload(); await pg.wait_for_timeout(1200)
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch()
        ctx=await b.new_context(viewport={"width":1280,"height":900}); pg=await ctx.new_page()
        errs=[]; pg.on("pageerror",lambda e: errs.append(str(e)))
        # off: no tab, and the address falls back to Activity
        await go(pg,"activity")
        check(await pg.evaluate(TABS)==["Activity","Campaigns","Evidence log"],"off: the Activity tabs are unchanged")
        await go(pg,"linkguard")
        check((await pg.evaluate("location.hash")).endswith("activity") or await pg.evaluate("document.body.dataset.page")=="activity","off: the page address falls back to Activity")
        # on
        with g.lock: g.settings["linkguard"]=True; g.cfg["linkguard"]=True
        g.cfg["linkguard_key"]="fake-ui-key"; g.cfg["linkguard_url"]="https://127.0.0.1:9/none"
        lg=g._lg(); lg.keys={"bad.example.test/a.sh"}; lg.meta={"fetched":time.time()-3600,"entries":1}
        lg.examine("see http://bad.example.test/a.sh"); lg.examine("see http://nowhere.example.test/x")
        await go(pg,"activity")
        check(await pg.evaluate(TABS)==["Activity","Campaigns","Evidence log","LinkGuard"],f"on: the LinkGuard tab appears ({await pg.evaluate(TABS)})")
        await go(pg,"linkguard")
        txt=await pg.inner_text("#main") if await pg.query_selector("#main") else await pg.inner_text("body")
        check("nothing is held, blocked or changed here" in txt and "not necessarily safe" in txt,"on: the page says it only reports and is not a safety claim")
        check("Key set." in txt and "List is current" in txt,f"on: the status line reads the key and the list ({txt[txt.find('Key set')-5:txt.find('Key set')+120]!r})")
        check("On the list" in txt and "bad.example.test" in txt and "nowhere.example.test" not in txt,"on: a listed link shows, a clear one does not")
        check(await pg.evaluate("document.querySelector('#side a.active span').textContent.trim()")=="Activity","on: Activity stays marked in the menu")
        # add and remove a host with the keyboard-reachable form
        await pg.fill("#lgVal","flagged.example.test"); await pg.select_option("#lgKind","flag_host"); await pg.click("#lgAdd"); await pg.wait_for_timeout(900)
        check("flagged.example.test" in await pg.inner_text("#lgInd"),"on: adding a host shows it in your lists")
        check("flagged.example.test" in lg.ind["flag_hosts"],"on: and it is stored")
        await pg.click("#lgInd button"); await pg.wait_for_timeout(900)
        check("flagged.example.test" not in await pg.inner_text("#lgInd"),"on: removing it takes it out")
        await pg.fill("#lgVal","not a host"); await pg.click("#lgAdd"); await pg.wait_for_timeout(600)
        check("lgInd" and "not a host" not in await pg.inner_text("#lgInd"),"on: a bad entry is refused")
        # layout and accessibility at phone and desktop widths, light and dark
        for vw in (320,390,768,1280):
            await pg.set_viewport_size({"width":vw,"height":900}); await go(pg,"linkguard")
            sw=await pg.evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth+1")
            check(sw,f"no sideways scroll at {vw}px")
            small=await pg.evaluate("[...document.querySelectorAll('#lgForm select, #lgForm input, #lgForm button, #lgRefresh, #lgForget, #lgInd button')].filter(e=>e.offsetParent).map(e=>{const r=e.getBoundingClientRect();return [e.id||e.textContent.trim(),Math.round(r.height)]}).filter(x=>x[1]<44)")
            if vw<=390: check(not small,f"controls are at least 44px tall at {vw}px ({small})")
            for scheme in ("light","dark"):
                await pg.emulate_media(color_scheme=scheme); await pg.add_script_tag(content=AXE)
                v=await pg.evaluate("""async()=>(await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}})).violations.map(v=>v.id+':'+v.nodes.length)""")
                check(not v,f"axe: no WCAG 2.1 AA problems ({scheme}, {vw}px) {v[:5]}")
        await pg.set_viewport_size({"width":1280,"height":900}); await pg.emulate_media(color_scheme="light"); await go(pg,"linkguard")
        # keyboard: tab reaches the kind list, the box and the button in that order
        await pg.focus("#lgKind"); await pg.keyboard.press("Tab")
        check(await pg.evaluate("document.activeElement.id")=="lgVal","keyboard: Tab goes from the kind list to the box")
        await pg.keyboard.press("Tab"); check(await pg.evaluate("document.activeElement.id")=="lgAdd","keyboard: then to the Add button")
        # forget deletes it all and the tab goes
        pg.on("dialog",lambda d: asyncio.ensure_future(d.accept()))
        await pg.click("#lgForget"); await pg.wait_for_timeout(1500)
        v=g.linkguard_view()
        check(v["findings"]==[] and v["entries"]==0 and all(not x for x in v["indicators"].values()),"forget: the list, your lists and the findings start again from nothing")
        check(not errs,f"no page errors ({errs[:2]})")
        await b.close()
asyncio.run(main())
print(f"testlinkguardui691: {ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
