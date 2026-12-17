# 6.79.1 assurance: the live page's short reuse of totals (two requests at once, a settings change, plain status never
# reuses), the rows control with browser storage blocked or holding a bad value, and changing rows keeps a Messages
# filter. Made-up demo data only.
import os, threading, time
SRC=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"demo_setup.py")).read().replace("18171","18279")
exec(SRC)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)

# --- reuse of totals ---
out=[]; errs=[]
def ask():
    try: out.append(g.status_now(wait=30))
    except Exception as e: errs.append(e)
ts=[threading.Thread(target=ask) for _ in range(4)]
[t.start() for t in ts]; [t.join() for t in ts]
check(not errs and len(out)==4 and all(o for o in out),"four page requests at once all get an answer")
check(getattr(g,"_status_live",False) is False,"and the live flag is clear afterwards")
mark={"_marker":1}; g._metrics_cache=(time.monotonic(),mark)
check(g.status()["metrics"] is not mark,"plain status never uses the page's reused totals")
check(g._metrics_for_page() is not mark,"outside a live page request the reused copy is ignored")
g._status_live=True
try:
    check(g._metrics_for_page() is mark,"inside a live page request a fresh copy is reused")
    g._metrics_cache=(time.monotonic()-g.METRICS_PAGE_TTL-1,mark)
    check(g._metrics_for_page() is not mark,"after a settings change the totals refresh within the reuse time")
finally:
    g._status_live=False
# --- browser storage ---
U="http://127.0.0.1:18279/#/"
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch()
        ctx=await b.new_context(); await ctx.add_init_script("Object.defineProperty(window,'localStorage',{get(){throw new Error('blocked')}})")
        pg=await ctx.new_page(); pe=[]; pg.on("pageerror",lambda e:pe.append(str(e)))
        await pg.goto(U+"messages"); await pg.wait_for_timeout(1500)
        check(await pg.evaluate("PGSZ")==25,"storage blocked: rows start at 25")
        await pg.evaluate("()=>{const s=document.createElement('select'); s.className='pgsz-sel'; s.innerHTML='<option>100</option>'; document.body.append(s); s.value='100'; s.dispatchEvent(new Event('change',{bubbles:true}));}")
        await pg.wait_for_timeout(300)
        check(await pg.evaluate("PGSZ")==100 and not pe,"and changing rows still works, with no page errors: %s"%pe)
        ctx2=await b.new_context(); await ctx2.add_init_script("try{localStorage.setItem('sgPageSize','37')}catch(e){}")
        pg2=await ctx2.new_page(); await pg2.goto(U+"messages"); await pg2.wait_for_timeout(1500)
        check(await pg2.evaluate("PGSZ")==25,"a stored value other than 25, 50 or 100 falls back to 25")
        await pg2.evaluate("()=>{Q.q='made-up filter'; Q.days=7;}")
        await pg2.evaluate("()=>{const s=document.createElement('select'); s.className='pgsz-sel'; s.innerHTML='<option>50</option>'; document.body.append(s); s.value='50'; s.dispatchEvent(new Event('change',{bubbles:true}));}")
        await pg2.wait_for_timeout(500)
        check(await pg2.evaluate("Q.q==='made-up filter' && Q.days===7 && Q.limit===50"),"changing rows keeps the Messages filter")
        await b.close()
asyncio.run(main())
print(f"testassurance6791: {ok} passed, {fail} failed")

raise SystemExit(1 if fail else 0)
