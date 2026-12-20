# 6.86.0: long tables fold on a phone (first five rows, then a button), rows are compact, nothing scrolls sideways,
# and desktop is unchanged. Made-up demo data; extra rows are copies of a real rendered row.
import sys
exec(open("demo_setup.py").read())
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch()
        for scheme in ("light","dark"):
            for w in (390,1280):
                ctx=await b.new_context(viewport={"width":w,"height":900},color_scheme=scheme); pg=await ctx.new_page()
                errs=[]; pg.on("pageerror",lambda e: errs.append(str(e)))
                await pg.goto("http://127.0.0.1:18171/#/home"); await pg.wait_for_timeout(800)
                await pg.evaluate("document.body.classList.add('advanced')")
                await pg.goto("http://127.0.0.1:18171/#/sources"); await pg.wait_for_timeout(2200)
                n0=await pg.evaluate("document.querySelectorAll('#srcTable tr:not(:first-child)').length")
                check(n0>=1,f"{scheme} {w}: a real source row rendered ({n0})")
                await pg.evaluate("""()=>{const t=document.getElementById('srcTable');const r=t.rows[1];for(let i=0;i<12;i++){const c=r.cloneNode(true);t.tBodies[0].appendChild(c);}}""")
                await pg.wait_for_timeout(400)
                total=await pg.evaluate("[...document.getElementById('srcTable').rows].filter(r=>!r.querySelector('th')).length")
                vis=await pg.evaluate("[...document.getElementById('srcTable').rows].filter(r=>!r.querySelector('th')&&r.offsetParent!==null).length")
                btn=pg.locator("button.tbl-more[data-for=srcTable]")
                check(await btn.count()==1,f"{scheme} {w}: one fold button")
                if w<=640:
                    check(vis==5,f"{scheme} {w}: five rows shown of {total} (saw {vis})")
                    check(await btn.is_visible() and (await btn.inner_text())==f"Show all {total}",f"{scheme} {w}: button says Show all {total}")
                    check(await btn.get_attribute("aria-expanded")=="false",f"{scheme} {w}: collapsed state announced")
                    await btn.click(); await pg.wait_for_timeout(200)
                    vis2=await pg.evaluate("[...document.getElementById('srcTable').rows].filter(r=>!r.querySelector('th')&&r.offsetParent!==null).length")
                    check(vis2==total and (await btn.inner_text())=="Show fewer" and await btn.get_attribute("aria-expanded")=="true",f"{scheme} {w}: opens to all {total}")
                    # a refresh of the table keeps it open
                    await pg.evaluate("()=>{const t=document.getElementById('srcTable');t.innerHTML=t.innerHTML}"); await pg.wait_for_timeout(300)
                    vis3=await pg.evaluate("[...document.getElementById('srcTable').rows].filter(r=>!r.querySelector('th')&&r.offsetParent!==null).length")
                    check(vis3==total,f"{scheme} {w}: stays open after the table is redrawn")
                    await btn.click(); await pg.wait_for_timeout(200)
                    check(await pg.evaluate("[...document.getElementById('srcTable').rows].filter(r=>!r.querySelector('th')&&r.offsetParent!==null).length")==5,f"{scheme} {w}: folds again")
                    # compact: the 24 h and 7 days figures share a line with the repeater name
                    ys=await pg.evaluate("""()=>{const r=document.getElementById('srcTable').rows[1];return [...r.querySelectorAll('td[data-label]')].map(c=>Math.round(c.getBoundingClientRect().top))}""")
                    check(len(set(ys))<len(ys),f"{scheme} {w}: short facts share lines {ys}")
                    h=await pg.evaluate("Math.round(document.getElementById('srcTable').rows[1].getBoundingClientRect().height)")
                    check(h<=185,f"{scheme} {w}: a source row is compact ({h}px)")
                else:
                    check(vis==total,f"{scheme} {w}: desktop shows every row")
                    check(not await btn.is_visible(),f"{scheme} {w}: no fold button on desktop")
                check(await pg.evaluate("document.documentElement.scrollWidth<=innerWidth"),f"{scheme} {w}: Sources no sideways scroll")
                for name in ("campaigns","blocks"):
                    await pg.goto("http://127.0.0.1:18171/#/"+name); await pg.wait_for_timeout(1500)
                    check(await pg.evaluate("document.documentElement.scrollWidth<=innerWidth"),f"{scheme} {w}: {name} no sideways scroll")
                check(not errs,"no page errors "+str(errs[:1]))
                await ctx.close()
        await b.close()
asyncio.run(main())
print(f"{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
