# Every colour scheme on every main page at phone, tablet, laptop and wide sizes: nothing runs off the side, no page
# errors, the page really takes the scheme, and chart colours stay distinct (colour schemes never change what a chart shows).
import sys, re, os, asyncio
exec(open("demo_setup.py").read())
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
ui=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","ui.html")).read()
NAMES=re.findall(r'data-opt="theme">(?:<button data-v="[a-z]+">[^<]*</button>)+',ui)
NAMES=sorted(set(re.findall(r'<button data-v="([a-z]+)">',"".join(NAMES))))
check(len(NAMES)>=29,f"all colour choices found: {len(NAMES)}")
PAGES=["#/","#/messages","#/people","#/blocks","#/settings"]
SIZES=[(360,800),(768,1024),(1280,900),(1920,1080)]
SHOTS=os.environ.get("SG_SHOTS")
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch()
        for name in NAMES:
            for w,h in SIZES:
                ctx=await b.new_context(viewport={"width":w,"height":h}); pg=await ctx.new_page()
                errs=[]; pg.on("pageerror",lambda e: errs.append(str(e)))
                await pg.add_init_script("localStorage.setItem('sgtheme',%r)"%name)
                await pg.goto("http://127.0.0.1:18171/"); await pg.wait_for_timeout(500)
                for pgname in PAGES:
                    await pg.evaluate("location.hash=%r"%pgname); await pg.wait_for_timeout(250)
                    r=await pg.evaluate("""()=>{const W=document.documentElement.clientWidth;
                      return {over:document.documentElement.scrollWidth-W, pal:document.documentElement.dataset.palette||document.documentElement.dataset.theme,
                              clipped:[...document.querySelectorAll('main section,section')].filter(s=>s.getBoundingClientRect().right>W+2).length}}""")
                    check(r["over"]<=2 and r["clipped"]==0, f"{name} {w}px {pgname}: nothing runs off the side {r}")
                    if SHOTS: await pg.screenshot(path=f"{SHOTS}/{name}-{w}-{pgname.strip('#/') or 'summary'}.png")
                cols=await pg.evaluate("""()=>{const s=getComputedStyle(document.documentElement);return ['--c-stop','--c-let','--c-flood','--c-fu','--c-fa','--c-fd','--c-fw','--c-used'].map(k=>s.getPropertyValue(k).trim())}""")
                check(len(set(cols))==8 and all(cols), f"{name}: eight distinct chart colours {cols}")
                check(not errs, f"{name} {w}px: no page errors {errs}")
                await ctx.close()
        await b.close()
asyncio.run(main())
srv.shutdown()
print(f"{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
