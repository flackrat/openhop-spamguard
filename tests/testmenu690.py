# 6.90.0: the menu layout. Channels has its own entry, FloodGuard's settings are a tab on the FloodGuard page, Campaigns
# sits with Activity, Settings holds General and Display. Checked with and without Advanced, at phone and desktop
# widths, by keyboard, with old links, no page left unreachable, no sideways scroll, 44px targets, axe. Made-up data.
import sys, os, asyncio, random
exec(open("demo_setup.py").read())
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
from playwright.async_api import async_playwright
AXE=open(os.environ.get("AXE_JS", os.path.join(REPO,"tests",".axe","node_modules","axe-core","axe.min.js"))).read()
U="http://127.0.0.1:18171/#/"
NAV="""()=>[...document.querySelectorAll('#side .grp')].map(g=>[g.querySelector('.grp-h').textContent.trim(),[...g.querySelectorAll('a')].filter(a=>a.offsetParent||getComputedStyle(a).display!='none').map(a=>a.querySelector('span').textContent.trim())])"""
TABS="""()=>{const e=document.getElementById('subTabs'); return e.hidden?[]:[...e.querySelectorAll('a')].map(a=>a.textContent.trim())}"""
ACTIVE="""()=>[...document.querySelectorAll('#side a.active')].map(a=>a.querySelector('span').textContent.trim())"""
async def go(pg,page,adv):
    await pg.goto(U+"overview"); await pg.evaluate(f"localStorage.setItem('sgadv','{1 if adv else 0}')")
    await pg.goto(U+page); await pg.reload(); await pg.wait_for_timeout(900)
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch()
        ctx=await b.new_context(viewport={"width":1280,"height":900}); pg=await ctx.new_page()
        errs=[]; pg.on("pageerror",lambda e: errs.append(str(e)))
        # ---- without Advanced
        await go(pg,"overview",False)
        nav=await pg.evaluate(NAV)
        check(nav==[["Protection",["Messages","Blocks","FloodGuard"]],["Insight",["People","Channels","Spam and Flood Source"]],["System",["Settings","Health","Help"]]],f"menu groups without Advanced {nav}")
        for page,label in (("messages","Messages"),("blocks","Blocks"),("floodguard","FloodGuard"),("people","People"),("channels","Channels"),("sources","Spam and Flood Source"),("health","Health"),("help","Help"),("display","Settings")):
            await go(pg,page,False); a=await pg.evaluate(ACTIVE)
            check(a==[label],f"{page}: exactly {label} is marked in the menu ({a})")
        await go(pg,"settings",False)
        check(await pg.evaluate("location.hash")=="#/display" or await pg.locator('.page[data-page="display"].on').count()==1,"Settings without Advanced opens Display, not an empty page")
        for page in ("settings","fgsettings","campaigns","evidence","activity"):
            await go(pg,page,False); on=await pg.evaluate("document.querySelector('.page.on')&&document.querySelector('.page.on').dataset.page")
            check(on in ("overview","display"),f"{page} without Advanced does not show an Advanced page ({on})")
        await go(pg,"floodguard",False); check(await pg.evaluate(TABS)==[],"FloodGuard has no tab bar without Advanced")
        # a hint on the FloodGuard page for people without Advanced still reads true
        check("Advanced" in (await pg.inner_text("#fgSetHint")),"the FloodGuard page still says where the limits are without Advanced")
        # ---- with Advanced
        await go(pg,"overview",True)
        nav=await pg.evaluate(NAV)
        check(nav==[["Protection",["Messages","Blocks","FloodGuard"]],["Insight",["People","Channels","Spam and Flood Source","Activity"]],["System",["Settings","Health","Help"]]],f"menu groups with Advanced {nav}")
        expect={"settings":["General","Display"],"display":["General","Display"],"floodguard":["FloodGuard","FloodGuard settings"],"fgsettings":["FloodGuard","FloodGuard settings"],
                "activity":["Activity","Campaigns","Evidence log"],"campaigns":["Activity","Campaigns","Evidence log"],"evidence":["Activity","Campaigns","Evidence log"],
                "health":["Health","Updates"],"updates":["Health","Updates"],"blocks":[],"channels":[],"people":[],"sources":[]}
        owner={"settings":"Settings","display":"Settings","floodguard":"FloodGuard","fgsettings":"FloodGuard","activity":"Activity","campaigns":"Activity","evidence":"Activity","health":"Health","updates":"Health","blocks":"Blocks","channels":"Channels","people":"People","sources":"Spam and Flood Source"}
        for page,tabs in expect.items():
            await go(pg,page,True)
            t=await pg.evaluate(TABS); a=await pg.evaluate(ACTIVE)
            check(t==tabs,f"{page}: tabs {t}")
            check(a==[owner[page]],f"{page}: menu marks {owner[page]} ({a})")
            if tabs:
                cur=await pg.evaluate("document.querySelector('#subTabs a[aria-current=page]')&&document.querySelector('#subTabs a[aria-current=page]').getAttribute('href')")
                check(cur=="#/"+page,f"{page}: its own tab is the current one ({cur})")
        # every page can be reached from the menu or a tab
        reach=set()
        for page in expect:
            await go(pg,page,True)
            for h in await pg.evaluate("[...document.querySelectorAll('#side a, #subTabs a')].map(a=>a.getAttribute('href'))"): reach.add(h)
        pages=await pg.evaluate("[...document.querySelectorAll('.page')].map(e=>e.dataset.page)")
        missing=[x for x in pages if "#/"+x not in reach and x not in ("help","linkguard")]
        check(not missing,f"no page is left without a menu entry or tab ({missing})")
        # old links still land somewhere sensible
        for page in ("channels","fgsettings","campaigns","exceptions","held","lockdown"):
            await go(pg,page,True); on=await pg.evaluate("document.querySelector('.page.on')&&document.querySelector('.page.on').dataset.page"); check(bool(on),f"old link #/{page} shows a page ({on})")
        # keyboard: the menu is a plain tab order, Enter follows a link, focus lands on the new page heading
        await go(pg,"overview",True)
        await pg.focus('#side a[href="#/people"]'); await pg.keyboard.press("Tab"); f=await pg.evaluate("document.activeElement.getAttribute('href')")
        check(f=="#/channels",f"Tab from People reaches Channels ({f})")
        await pg.keyboard.press("Enter"); await pg.wait_for_timeout(600)
        f=await pg.evaluate("[location.hash, document.activeElement.tagName]"); check(f[0]=="#/channels" and f[1] in ("H1","H2"),f"Enter opens Channels and moves focus to its heading {f}")
        await go(pg,"floodguard",True); await pg.focus('#subTabs a[href="#/fgsettings"]'); await pg.keyboard.press("Enter"); await pg.wait_for_timeout(600)
        check(await pg.evaluate("location.hash")=="#/fgsettings" and await pg.locator('.page[data-page="fgsettings"].on').count()==1,"the FloodGuard settings tab opens by keyboard")
        check(not errs,"no page errors "+str(errs[:1]))
        await ctx.close()
        # ---- phone and desktop: fit, targets, scan
        for vw,vh,mob in ((320,700,True),(390,844,True),(768,900,False),(1280,900,False)):
            for adv in (False,True):
                ctx=await b.new_context(viewport={"width":vw,"height":vh},is_mobile=mob,has_touch=mob); pg=await ctx.new_page()
                for page in ("overview","blocks","floodguard","fgsettings","channels","people","sources","activity","campaigns","settings","display","health","updates"):
                    await go(pg,page,adv)
                    w=await pg.evaluate("document.documentElement.scrollWidth"); check(w<=vw+2,f"{vw}px adv={adv} {page}: no sideways scroll ({w})")
                    h=await pg.evaluate("[...document.querySelectorAll('#subTabs a')].filter(a=>a.offsetParent).map(a=>Math.round(a.getBoundingClientRect().height))")
                    check(all(x>=44 for x in h),f"{vw}px adv={adv} {page}: tabs at least 44px tall {h}")
                if mob:
                    await go(pg,"overview",adv); await pg.click("#menuBtn"); await pg.wait_for_timeout(400)
                    h=await pg.evaluate("[...document.querySelectorAll('#side a')].filter(a=>a.offsetParent).map(a=>Math.round(a.getBoundingClientRect().height))")
                    check(all(x>=44 for x in h),f"{vw}px adv={adv}: menu links at least 44px tall {h}")
                    vis=await pg.evaluate("[...document.querySelectorAll('#side a')].filter(a=>a.offsetParent).every(a=>{const r=a.getBoundingClientRect();return r.bottom<=innerHeight+1||document.getElementById('side').scrollHeight>document.getElementById('side').clientHeight})")
                    check(vis,f"{vw}px adv={adv}: every menu link can be reached (fits or scrolls)")
                    await pg.click('#side a[href="#/channels"]'); await pg.wait_for_timeout(500)
                    check(await pg.evaluate("location.hash")=="#/channels" and not await pg.evaluate("document.body.classList.contains('menu-open')"),f"{vw}px adv={adv}: choosing Channels closes the menu")
                await ctx.close()
        for scheme in ("light","dark"):
            for vw,vh,mob in ((1280,900,False),(390,844,True)):
                ctx=await b.new_context(viewport={"width":vw,"height":vh},color_scheme=scheme,is_mobile=mob,has_touch=mob); pg=await ctx.new_page(); found=[]
                for page in ("channels","floodguard","fgsettings","activity","campaigns","settings","display"):
                    await go(pg,page,True); await pg.add_script_tag(content=AXE)
                    v=await pg.evaluate("""async()=>(await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}})).violations.map(v=>v.id+':'+v.nodes.length)""")
                    found+=[page+"/"+x for x in v]
                check(not found,f"axe: no WCAG 2.1 AA problems ({scheme}, {vw}px) {found[:5]}")
                await ctx.close()
        await b.close()
asyncio.run(main())
print(f"testmenu690: {ok} passed, {fail} failed")
