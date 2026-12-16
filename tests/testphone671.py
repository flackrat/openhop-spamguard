# 6.68.0: the phone view. Long text is trimmed to two lines with a More button, Help folds into headings,
# Blocks shows five at a time with Remove and Change side by side, and the new folds open on a wide screen.
# Made-up demo data; an axe scan with the folds open and closed.
import os
SRC=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"demo_setup.py")).read().replace("18171","18199")
exec(SRC)
REPO=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AXE=open(os.environ.get("AXE_JS", os.path.join(REPO,"tests",".axe","node_modules","axe-core","axe.min.js"))).read()
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
for _m in sg.SETTINGS_META:
    if _m.get("group")=="Experimental" and _m.get("type")=="bool": g.cfg[_m["key"]]=True     # several on, as a tinkerer would have
U="http://127.0.0.1:18199/#/"
async def sc(loc):
    """A click that survives a slow runner: a longer wait, then once more by force if the page was still settling."""
    try: await loc.click(timeout=20000)
    except Exception:
        await loc.scroll_into_view_if_needed(timeout=10000)
        await loc.click(timeout=30000, force=True)

async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch()
        # ---- phone
        ctx=await b.new_context(viewport={"width":390,"height":800}); pg=await ctx.new_page()
        errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
        async def scan(name):
            await pg.add_script_tag(content=AXE)
            v=await pg.evaluate("""async()=>(await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}})).violations.map(v=>v.id+':'+v.nodes.length)""")
            check(not v,f"phone {name}: axe finds nothing: {v}")
        await pg.goto(U+"help"); await pg.wait_for_timeout(1500)
        H=".page[data-page=help] "
        n=await pg.locator(H+"details.mfold").count()
        check(n>=7,f"Help is split into folds: {n}")
        check(await pg.locator(H+"details.mfold[open]").count()==0,"Help folds start closed on a phone")
        h0=await pg.evaluate("document.documentElement.scrollHeight")
        check(h0<2200,f"Help is short when folded: {h0}px")
        await sc(pg.locator(H+"details.mfold>summary").first); await pg.wait_for_timeout(200)
        check(await pg.locator(H+"details.mfold[open]").count()==1,"a fold opens when tapped")
        await scan("help")
        await pg.goto(U+"blocks"); await pg.wait_for_timeout(1500)
        check(await pg.locator("#blocks > li").count()<=5,"Blocks shows at most five at first")
        check(await pg.locator("#blocksFold button").count()>=1,"and offers to show more")
        row=pg.locator("#blocks > li:has(.blk-change)").first
        if await row.count():
            a=await row.locator(".acts button").first.bounding_box(); c=await row.locator("summary").bounding_box()
            check(a and c and abs(a["y"]-c["y"])<30,f"Remove and Change sit on one line: {a and a['y']} {c and c['y']}")
        check(await pg.locator("#qualMore").count()==1 and await pg.get_attribute("#qualMore","open") is None,"the quality figures are folded behind a headline")
        check(len((await pg.text_content("#qualHead") or "").strip())>10 if await pg.is_visible("#qualSec") else True,"with a headline line")
        await scan("blocks")
        await pg.goto(U+"floodguard"); await pg.wait_for_timeout(1800)
        # 6.78.0: FloodGuard's own long notes now sit behind a fold, so a long made-up note is put on the page to test the trimming
        await pg.evaluate("""()=>{const pg=document.querySelector('.page.on'); const p=document.createElement('p'); p.className='explain'; p.textContent=Array(14).fill('A made-up note of several sentences that runs on long enough to need folding on a phone.').join(' '); pg.prepend(p); phoneTrim();}""")
        await pg.wait_for_timeout(300)
        mb=pg.locator(".page.on .more-btn.on")
        check(await mb.count()>=1,"long notes get a More button")
        if await mb.count():
            p0=await mb.first.evaluate("e=>e.previousElementSibling.clientHeight")
            await sc(mb.first); await pg.wait_for_timeout(200)
            p1=await mb.first.evaluate("e=>e.previousElementSibling.clientHeight") if await mb.count() else 0
            check(await pg.locator(".page.on .more-btn[aria-expanded=true]").count()==1 and p1>=p0,"More opens the whole note")
        # chart drill-downs: keyboard, whole-chart taps, a spoken note when filtered, an empty chart says so
        if await pg.locator("#chartAirKind").count() and await pg.is_visible("#chartAirKind"):
            await sc(pg.locator("#chartAirKind + details summary")); await pg.wait_for_timeout(200)
            btn=pg.locator("#chartAirKind + details button[data-hrbtn]").first
            check(await btn.count()==1,"the numbers table has a button for each hour")
            await btn.focus(); await pg.keyboard.press("Enter"); await pg.wait_for_timeout(500)
            check(await pg.locator("#airHour").count()==1 and len((await pg.text_content("#airHour")).strip())>5,"a keyboard user can open an hour")
            await pg.locator("#airHour").evaluate("e=>e.remove()") if False else None
            box=await pg.locator("#chartAirKind svg").bounding_box()
            await pg.mouse.click(box["x"]+box["width"]*0.55, box["y"]+2); await pg.wait_for_timeout(400)
            check(await pg.locator("#chartAirKind svg").count()==1,"a tap on the empty top of the chart is handled")
        chips=pg.locator("#floodLegend button.fk")
        if await chips.count()>=2:
            await sc(chips.first); await pg.wait_for_timeout(300)
            check("Hidden" in (await pg.text_content("#floodLegend .fnote") or ""),"turning a series off is announced")
            await sc(pg.locator("#floodLegend button.fk").first); await pg.wait_for_timeout(200)
        msg=await pg.evaluate("""()=>{ const el=document.querySelector('#chartJam'); columns(el,[{c:0,x:0,label:'a',full:'a',tip:'t'}],{every:1,segs:['c','x']}); return el.textContent; }""")
        check("Nothing to show" in msg,f"an empty chart says so: {msg}")
        await scan("floodguard")
        # named pages become links, and text that is already a link, a button or a heading is left alone
        await pg.goto(U+"floodguard"); await pg.wait_for_timeout(1500)
        await pg.evaluate("""()=>{ const s=document.querySelector('.page.on'); const p=document.createElement('p'); p.className='explain'; p.id='alT';
          p.innerHTML='Turn it on in Settings, or look on the Health page. It shows on the map and in Protection. Also in Messages.<button type=button id=alB>See it in Settings</button>'; s.appendChild(p); }""")
        try: await pg.wait_for_selector("#alT a.autolink",state="attached",timeout=15000)   # a slow runner takes longer than a fixed pause
        except Exception: pass
        await pg.wait_for_timeout(900)
        got=await pg.eval_on_selector_all("#alT a.autolink","a=>a.map(x=>x.textContent+'>'+x.getAttribute('href'))")
        check(got==["Settings>#/settings","Health>#/health","map>#/sources","Protection>#/","Messages>#/messages"],f"named pages are linked: {got}")
        lab=await pg.evaluate("(S.meta.map(m=>m.label).filter(l=>l.length>=14&&l.length<=80&&!/[^\\w ,'-]/.test(l))[0])")
        await pg.evaluate("l=>{ const p=document.createElement('p'); p.className='explain'; p.id='alS'; p.textContent='Turn on '+l+' to try it.'; document.querySelector('.page.on').appendChild(p); }",lab)
        try: await pg.wait_for_selector("#alS a.autolink",state="attached",timeout=15000)
        except Exception: pass
        got2=await pg.eval_on_selector_all("#alS a.autolink","a=>a.map(x=>x.textContent)")
        check(len(got2)==1 and got2[0].lower()==lab.lower(),f"a setting's name in text is a link: {got2} for {lab}")
        await sc(pg.locator("#alS a")); await pg.wait_for_timeout(700)
        check("#/settings" in pg.url and (await pg.input_value("#setFind")).lower()==lab.lower(),"and it opens Settings searched for that setting")
        await pg.goto(U+"floodguard"); await pg.wait_for_timeout(1500)
        await pg.evaluate("()=>{ document.querySelectorAll('#alT,#alS').forEach(x=>x.remove()); const s=document.querySelector('.page.on'); const p=document.createElement('p'); p.className='explain'; p.id='alT'; p.innerHTML='Turn it on in Settings, or look on the Health page. It shows on the map and in Protection. Also in Messages.<button type=button id=alB>See it in Settings</button>'; s.appendChild(p); }")
        try: await pg.wait_for_selector("#alT a.autolink",state="attached",timeout=15000)
        except Exception: pass
        await pg.wait_for_timeout(800)
        check(await pg.locator("#alB a").count()==0,"a button's own text is not turned into a link")
        n1=await pg.locator("#alT a").count(); await pg.wait_for_timeout(700)
        check(await pg.locator("#alT a").count()==n1,"running again adds nothing")
        await scan("linked text")
        await sc(pg.locator("#alT a",has_text="Health")); await pg.wait_for_timeout(500)
        check("#/health" in pg.url,"a link goes to its page")
        await pg.goto(U+"health"); await pg.wait_for_timeout(1500)
        check(await pg.locator("#hRelease .exlist").count()==1 and await pg.locator("#hRelease .exlist li").first.is_hidden(),"Experimental settings on Health are a count with the list folded")
        check(len((await pg.text_content("#hRelease")).split("Show which")[0])<700,"and the release summary is short")
        await scan("health")
        await sc(pg.locator("#hRelease .exlist summary")); await pg.wait_for_timeout(600)
        check(await pg.locator("#hRelease .exlist li").first.is_visible(),"Show which lists them")
        await pg.evaluate("typeof S!=='undefined'&&S&&renderHealth(S)"); await pg.wait_for_timeout(200)
        check(await pg.locator("#hRelease .exlist li").first.is_visible(),"and the list stays open when the page refreshes")
        await scan("health open")
        lab=await pg.locator("#hRelease .exlist li a").first.text_content()
        await sc(pg.locator("#hRelease .exlist li a").first); await pg.wait_for_timeout(900)
        check("#/settings" in pg.url and (await pg.input_value("#setFind"))==lab,f"an Experimental setting on Health opens that setting in Settings: {pg.url} {lab}")
        check(lab.lower() in (await pg.inner_text(".page[data-page=settings]")).lower(),"and it is the setting shown")
        await pg.goto(U+"health"); await pg.wait_for_timeout(800)
        await pg.goto(U+""); await pg.wait_for_timeout(1500)
        check(await pg.evaluate("document.querySelector('#protMore')&&!document.querySelector('#protMore').open"),"Protection details are folded on a phone")
        order=await pg.evaluate("[...document.querySelectorAll('.page[data-page=overview] > section')].filter(s=>s.offsetHeight).map(s=>s.id)")
        check(order.index("plainSec")<order.index("lvlSec") if "plainSec" in order and "lvlSec" in order else True,"the plain answers come before the controls")
        await scan("overview")
        check(not errs,f"no page errors: {errs}")
        await ctx.close()
        # ---- wide: folds open, no More buttons, nothing trimmed
        ctx=await b.new_context(viewport={"width":1280,"height":900}); pg=await ctx.new_page()
        await pg.goto(U+"help"); await pg.wait_for_timeout(1500)
        check(await pg.locator(".page[data-page=help] details.mfold:not([open])").count()==0,"on a wide screen every fold is open")
        await pg.goto(U+"floodguard"); await pg.wait_for_timeout(1800)
        check(await pg.locator(".page.on .more-btn.on").count()==0 and await pg.locator("p.trim").count()==0,"and nothing is trimmed")
        await b.close()
asyncio.run(main())
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
