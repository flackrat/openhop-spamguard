# 6.76.0: on a phone only long text is folded behind More. A short paragraph shows in full with no button, a long one
# gets one button that opens and closes it, a re-check never doubles the button, and a wide screen folds nothing.
# Made-up demo data and made-up text.
import os
SRC=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"demo_setup.py")).read().replace("18171","18198")
exec(SRC)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
U="http://127.0.0.1:18198/#/"
SHORT="A short note of a couple of sentences. It says one thing and then it stops, with a little more to read here."
LONG=" ".join(["This is a made-up paragraph of several sentences that goes on for a good while so it needs many lines on a phone."]*12)
INJ="""([s,l])=>{const pg=document.querySelector('.page.on');
 for(const o of pg.querySelectorAll('[data-t676]')) o.remove();
 const mk=(t,id)=>{const p=document.createElement('p');p.className='explain';p.dataset.t676=id;p.textContent=t;pg.prepend(p);};
 mk(l,'long'); mk(s,'short'); phoneTrim(); }"""
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch()
        for w in (320,390,430):
            ctx=await b.new_context(viewport={"width":w,"height":800}); pg=await ctx.new_page()
            errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
            await pg.goto(U+"help"); await pg.wait_for_timeout(1500)
            await pg.goto(U+"channels"); await pg.wait_for_timeout(1500)
            await pg.evaluate(INJ,[SHORT,LONG]); await pg.wait_for_timeout(400)
            sh=pg.locator("p[data-t676=short]"); lg=pg.locator("p[data-t676=long]")
            check(await sh.evaluate("e=>!e.classList.contains('trim')") and not await sh.evaluate("e=>e.nextElementSibling&&e.nextElementSibling.classList.contains('more-btn')"),f"{w}px: a short paragraph has no button and is not trimmed")
            check(await lg.evaluate("e=>e.classList.contains('trim')") and await lg.evaluate("e=>e.nextElementSibling.classList.contains('more-btn')"),f"{w}px: a long paragraph is trimmed with a button")
            btn=pg.locator("p[data-t676=long] + .more-btn")
            h0=await lg.evaluate("e=>e.clientHeight")
            await btn.click(); await pg.wait_for_timeout(150)
            h1=await lg.evaluate("e=>e.clientHeight")
            check(h1>h0 and (await btn.text_content())=="Less" and await btn.get_attribute("aria-expanded")=="true",f"{w}px: More opens it ({h0} to {h1})")
            await pg.evaluate("phoneTrim();phoneTrim()"); await pg.wait_for_timeout(200)
            check(await pg.locator("p[data-t676=long] + .more-btn").count()==1,f"{w}px: re-checking never doubles the button")
            check(await lg.evaluate("e=>!e.classList.contains('trim')"),f"{w}px: an opened paragraph stays open after a re-check")
            await btn.click(); await pg.wait_for_timeout(150)
            check(await lg.evaluate("e=>e.classList.contains('trim')") and (await btn.text_content())=="More",f"{w}px: Less folds it again")
            # leave and come back: still one button, short still has none
            await pg.goto(U+"overview"); await pg.wait_for_timeout(500); await pg.goto(U+"channels"); await pg.wait_for_timeout(800)
            await pg.evaluate(INJ,[SHORT,LONG]); await pg.wait_for_timeout(300)
            check(await pg.locator("p[data-t676=long] + .more-btn").count()==1 and await pg.locator("p[data-t676=short] + .more-btn").count()==0,f"{w}px: after moving between pages still one button on the long one and none on the short one")
            check(not errs,f"{w}px: no page errors {errs}")
            await ctx.close()
        ctx=await b.new_context(viewport={"width":1200,"height":800}); pg=await ctx.new_page()
        await pg.goto(U+"channels"); await pg.wait_for_timeout(1500)
        await pg.evaluate(INJ,[SHORT,LONG]); await pg.wait_for_timeout(300)
        check(await pg.locator("p.trim").count()==0 and await pg.locator(".page.on .more-btn.on").count()==0,"a wide screen folds nothing")
        await b.close()
asyncio.run(main())
print(f"testphonetrim676: {ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
