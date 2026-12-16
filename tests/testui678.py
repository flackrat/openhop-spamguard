# 6.78.0 (page): one rows-at-a-time control (25, 50, 100) shared by every list that shows more, remembered; Replay Watch
# names the packet kind; the update note never cuts a word; the held summary keeps flood packets apart from messages;
# the flood entry table sits on Spam and flood sources; the FloodGuard opening card shows three numbers and folds the rest.
# Made-up demo data and made-up text.
import os
SRC=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"demo_setup.py")).read().replace("18171","18278")
exec(SRC)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
U="http://127.0.0.1:18278/#/"
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch()
        for name,vp in (("phone",{"width":390,"height":800}),("tablet",{"width":820,"height":1100}),("desktop",{"width":1280,"height":900})):
            ctx=await b.new_context(viewport=vp); pg=await ctx.new_page()
            errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
            await pg.goto(U+"overview"); await pg.wait_for_timeout(1500)
            await pg.evaluate("()=>{const a=document.getElementById('advToggle'); if(a&&!a.checked){a.checked=true; a.onchange&&a.onchange();}}")
            # --- rows control on a shared list ---
            await pg.goto(U+"activity"); await pg.wait_for_timeout(1200)
            await pg.evaluate("""()=>{ localStorage.removeItem('sgPageSize'); PGSZ=50; delete FOLD.activity; fold('activity','activityMore',Array.from({length:130},(_,i)=>`<tr><td>row ${i}</td></tr>`),'');}""")
            n=await pg.evaluate("document.querySelectorAll('#activity tr').length")
            check(n==50,f"{name}: shows 50 rows to begin with ({n})")
            check(await pg.locator("#activityMore .pgsz-sel").count()==1,f"{name}: a rows control sits with the list")
            opts=await pg.locator("#activityMore .pgsz-sel option").all_text_contents()
            check(opts==["25","50","100"],f"{name}: the choices are 25, 50 and 100: {opts}")
            await pg.select_option("#activityMore .pgsz-sel","25"); await pg.wait_for_timeout(200)
            n=await pg.evaluate("document.querySelectorAll('#activity tr').length")
            check(n==25,f"{name}: choosing 25 shows 25 ({n})")
            check(await pg.evaluate("localStorage.getItem('sgPageSize')")=="25",f"{name}: the choice is remembered")
            await pg.click("#activityMore button:has-text('Show 25 more')"); await pg.wait_for_timeout(150)
            check(await pg.evaluate("document.querySelectorAll('#activity tr').length")==50,f"{name}: Show 25 more adds 25")
            await pg.select_option("#activityMore .pgsz-sel","100"); await pg.wait_for_timeout(200)
            check(await pg.evaluate("document.querySelectorAll('#activity tr').length")==100,f"{name}: choosing 100 shows 100")
            check(await pg.evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth+1"),f"{name}: no sideways scroll with the control")
            # a reload keeps the choice
            await pg.reload(); await pg.wait_for_timeout(1200)
            check(await pg.evaluate("PGSZ")==100,f"{name}: after a reload the page size is still 100")
            await pg.evaluate("localStorage.removeItem('sgPageSize')")
            # --- the update note never cuts a word ---
            t=await pg.evaluate("""()=>[clipWords('one two three four five six seven eight nine ten eleven twelve',30), clipWords('short',30), clipWords('abcdefghijklmnopqrstuvwxyz0123456789',20)]""")
            check(t[0].endswith("…") and not t[0].rstrip("…").endswith(("elev","eleve")) and t[0].rstrip("…").split(" ")[-1] in "one two three four five six seven eight nine ten eleven twelve".split(),f"{name}: cut at a whole word: {t[0]}")
            check(t[1]=="short" and t[2].endswith("…"),f"{name}: short text untouched, one long word still cut: {t}")
            # --- replay watch names the packet kind ---
            await pg.goto(U+"overview"); await pg.wait_for_timeout(800)
            names=await pg.evaluate("""()=>[rwKindName({ptype:2}), rwKindName({ptype:5,tag:'7A'}), rwKindName({ptype:6,tag:'7A'}), rwKindName({}), rwKindName({ptype:0})]""")
            check(names[0]=="Direct message (contents encrypted)" and names[1]=="Channel message, channel tag 7A (contents encrypted)" and names[3]=="Unknown packet" and names[4]=="Request (contents encrypted)",f"{name}: kind names: {names}")
            # --- the held summary keeps flood packets apart ---
            h=await pg.evaluate("""()=>{ const d=JSON.parse(JSON.stringify(S)); d.held_summary={week:{held:1000,campaigns:30,flood:950,routes:15,newcomers:0,other:5,released:1,expired:0,days:7,share_released:3},month:{held:1,campaigns:1,flood:0,routes:0,other:0,released:0,expired:0,days:1},prev:{held:0},now:null,labels:{month:'December',prev:'November'}}; renderHeldSummary(d); return document.querySelector('#heldSumGrid').innerText; }""")
            check("Flood packets stopped (not messages)" in h and "950" in h,f"{name}: flood packets on their own line: {h[:120]!r}")
            check("50" in h and "messages held" in h,f"{name}: the ring counts messages only (50): {h[:160]!r}")
            # --- the attack line compares with the usual hour ---
            # --- spam and flood sources ---
            await pg.goto(U+"sources"); await pg.wait_for_timeout(1000)
            check(await pg.locator("h2:has-text('Spam and flood sources')").count()>=1,f"{name}: the page is called Spam and flood sources")
            check(await pg.locator("#floodSrcPageSec").count()==1 and await pg.locator("#floodSrcPageSec #floodSrc").count()==1,f"{name}: the flood entry table is on that page")
            nav=await pg.evaluate("document.querySelector('[data-nav=sources]').textContent")
            check("Spam and flood sources" in nav,f"{name}: the menu says so: {nav!r}")
            # --- FloodGuard: one line and three numbers ---
            await pg.goto(U+"floodguard"); await pg.wait_for_timeout(1200)
            check(await pg.locator("#floodSrcSec #floodSrc").count()==0 and await pg.locator("#floodSrcLine").count()==1,f"{name}: FloodGuard keeps one line and a link, not the table")
            check(await pg.evaluate("[...document.querySelectorAll('#floodSrcLine a')].some(a=>a.getAttribute('href')==='#/sources')"),f"{name}: the line links to Spam and flood sources")
            check(await pg.evaluate("document.documentElement.scrollWidth<=document.documentElement.clientWidth+1"),f"{name}: FloodGuard has no sideways scroll")
            print(name,"errors:",errs); check(not errs,f"{name}: no page errors {errs}")
        await b.close()
asyncio.run(main())
print(f"testui678: {ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
