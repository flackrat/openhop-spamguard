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
            await pg.add_style_tag(content="html{font-size:200%!important}")
            for page in PAGES:
                await pg.evaluate("location.hash=%r" % ("#/" + page)); await pg.wait_for_timeout(300)
                over = await pg.evaluate("()=>document.documentElement.scrollWidth-document.documentElement.clientWidth")
                check(over <= 4, f"{theme} {page}: nothing runs off the side at 320 px and 200 percent text ({over} px)")
            anim = await pg.evaluate("()=>document.documentElement.classList.contains('sgfresh')")
            check(not anim, f"{theme}: the first-load fade-in class is gone after load, so refreshes never replay it")
            check(not errs, f"{theme}: no page errors {errs[:1]}")
            await ctx.close()
        await b.close()
asyncio.run(main())
print(f"testnarrow683: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
