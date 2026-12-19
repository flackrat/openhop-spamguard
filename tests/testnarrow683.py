# 6.83.0: at the smallest phone width (320 px) with text enlarged to 200 percent, nothing on the main pages runs off the
# side in the light, dark and a few other schemes, and a page that refreshes does not replay the fade-in.
import sys, re, os, asyncio
exec(open("demo_setup.py").read())
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
PAGES = ["overview", "floodguard", "channels", "blocks", "messages", "people", "sources", "help", "settings", "health", "activity", "campaigns"]
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for theme in ("light", "dark", "meshblue"):
            ctx = await b.new_context(viewport={"width": 320, "height": 640}); pg = await ctx.new_page()
            errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
            await pg.add_init_script("localStorage.setItem('sgtheme',%r)" % theme)
            await pg.goto("http://127.0.0.1:18171/"); await pg.wait_for_timeout(600)
            await pg.add_style_tag(content="html{font-size:200%!important}" + ("html,body,button,input,select,textarea{font-family:%s!important}" % os.environ.get("SG_FONT", "\"DejaVu Sans\",sans-serif")))
            for page in PAGES:
                await pg.evaluate("location.hash=%r" % ("#/" + page)); await pg.wait_for_timeout(300)
                over = await pg.evaluate("()=>document.documentElement.scrollWidth-document.documentElement.clientWidth")
                bad = await pg.evaluate("""()=>{const W=document.documentElement.clientWidth;return [...document.querySelectorAll('body *')].filter(e=>!(e instanceof SVGElement)&&e.getBoundingClientRect().width>2&&e.getBoundingClientRect().right>W+2.5&&getComputedStyle(e).position!=='fixed'&&!e.closest('svg,[hidden],.hidden')&&!(e.closest('details:not([open])')&&e.tagName!=='SUMMARY'&&!e.closest('summary'))&&e.offsetParent!==null).length}""")
                if over > 4: print("SCROLLW", page, await pg.evaluate("()=>{const W=document.documentElement.clientWidth;return [...document.querySelectorAll('body *')].filter(e=>e.scrollWidth>e.clientWidth+4&&e.clientWidth>0).slice(5,16).map(e=>[e.tagName,String(e.className).slice(0,24),e.textContent.trim().slice(0,14),e.scrollWidth,e.clientWidth,getComputedStyle(e).overflowX])}"))
                if over > 4 and not bad: print("WIDE", theme, page, await pg.evaluate("()=>{const W=document.documentElement.clientWidth;return [...document.querySelectorAll('body *')].filter(e=>e.getBoundingClientRect().right>W+2&&e.getBoundingClientRect().width>0).slice(0,4).map(e=>[e.tagName,String(e.className&&e.className.baseVal!==undefined?e.className.baseVal:e.className).slice(0,20),e.textContent.trim().slice(0,18),Math.round(e.getBoundingClientRect().right-W),getComputedStyle(e).position,e.offsetParent===null])}"))
                if bad: print("OFF", theme, page, await pg.evaluate("()=>{const W=document.documentElement.clientWidth;return [...document.querySelectorAll('body *')].filter(e=>!(e instanceof SVGElement)&&e.getBoundingClientRect().right>W+2.5&&e.offsetParent!==null).slice(0,3).map(e=>[e.tagName,e.className,e.textContent.trim().slice(0,20),Math.round(e.getBoundingClientRect().right-W)])}"))
                check(bad == 0, f"{theme} {page}: no element runs off the side at 320 px and 200 percent text ({bad})")
                check(over <= 4, f"{theme} {page}: the page itself is not wider than the screen ({over} px)")
            anim = await pg.evaluate("()=>document.documentElement.classList.contains('sgfresh')")
            check(not anim, f"{theme}: the first-load fade-in class is gone after load, so refreshes never replay it")
            check(not errs, f"{theme}: no page errors {errs[:1]}")
            await ctx.close()
        await b.close()
# layout around the breakpoints at normal text: nothing runs off, buttons never balloon, keyboard focus stays on screen
async def layout():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for w in (320, 375, 399, 400, 401, 480, 519, 520, 521, 540, 699, 700, 701, 768, 1280):
            ctx = await b.new_context(viewport={"width": w, "height": 800}); pg = await ctx.new_page()
            await pg.goto("http://127.0.0.1:18171/"); await pg.wait_for_timeout(600)
            for page in ("overview", "messages", "people", "blocks", "settings"):
                await pg.evaluate("location.hash=%r" % ("#/" + page)); await pg.wait_for_timeout(250)
                r = await pg.evaluate("""()=>{const W=document.documentElement.clientWidth;
                  const tall=[...document.querySelectorAll('button')].filter(b=>b.offsetParent!==null&&b.getBoundingClientRect().height>130&&!b.classList.contains('q-open')).length;
                  return {over:document.documentElement.scrollWidth-W,tall}}""")
                check(r["over"] <= 4, f"{w}px {page}: no sideways overflow ({r['over']})")
                if r["tall"] and w==1280: print("CHAIN", await pg.evaluate("()=>{let e=[...document.querySelectorAll('.ppl-more .q-chip')].find(b=>b.getBoundingClientRect().height>130);const o=[];while(e&&o.length<5){const c=getComputedStyle(e);o.push([e.tagName,e.className,c.display,c.whiteSpace,c.overflowWrap,Math.round(e.getBoundingClientRect().width),c.flex,c.maxWidth]);e=e.parentElement}return o}"))
                if r["tall"]: print("TALL", w, page, await pg.evaluate("()=>[...document.querySelectorAll('button')].filter(b=>b.offsetParent!==null&&b.getBoundingClientRect().height>130&&!b.classList.contains('q-open')).slice(0,3).map(b=>[b.textContent.trim().slice(0,25),Math.round(b.getBoundingClientRect().width),Math.round(b.getBoundingClientRect().height),b.className,b.parentElement.className])"))
                check(r["tall"] == 0, f"{w}px {page}: no button grows into a tall block ({r['tall']})")
            # the brand row keeps one line on wide enough screens
            hh = await pg.evaluate("()=>{const e=document.querySelector('.brand-fg');return e?e.getBoundingClientRect().height:0}")
            if w in (320,1280): print("BRANDW", w, await pg.evaluate("()=>{const e=document.querySelector('.brand-fg');return [e.getBoundingClientRect().width,getComputedStyle(e).flexWrap,e.parentElement.className,e.parentElement.getBoundingClientRect().width]}"), hh, await pg.evaluate("()=>{const e=document.querySelector('.brand-fg');return e?[...e.children].map(c=>[c.tagName,c.className,Math.round(c.getBoundingClientRect().width),Math.round(c.getBoundingClientRect().height)]):0}"))
            if w >= 701: check(hh < 60, f"{w}px: the brand row stays compact ({hh:.0f}px)")
            # keyboard: the first twenty things reachable by Tab are all on screen
            await pg.evaluate("location.hash='#/overview'"); await pg.wait_for_timeout(250)
            off = 0
            for _ in range(20):
                await pg.keyboard.press("Tab")
                off += await pg.evaluate("()=>{const e=document.activeElement;if(!e||e===document.body)return 0;const r=e.getBoundingClientRect();return (r.right>document.documentElement.clientWidth+2||r.left<-2)?1:0}")
            check(off == 0, f"{w}px: Tab never lands on a control that is off screen ({off})")
            await ctx.close()
        await b.close()
asyncio.run(main())
asyncio.run(layout())
print(f"testnarrow683: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
