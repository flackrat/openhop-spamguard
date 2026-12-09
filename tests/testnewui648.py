# The 6.48 additions in a browser: device names on People, the airtime breakdown and openHop's advert limit on
# FloodGuard's page, a reaction in Messages and the new Health readings. Desktop and phone, light and dark, with an
# axe scan of each page. Made-up demo data. Saves screenshots when SHOTS is set.
import os, json, struct
SRC=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"demo_setup.py")).read().replace("18171","18193")
exec(SRC)
from Crypto.PublicKey import ECC
from Crypto.Signature import eddsa
REPO=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AXE=open(os.environ.get("AXE_JS", os.path.join(REPO,"tests",".axe","node_modules","axe-core","axe.min.js"))).read()
SHOTS=os.environ.get("SHOTS")
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
# a device that renamed itself, and a name two devices use
def adv(name, k, ts):
    pub=k.public_key().export_key(format="raw"); app=bytes([0x81])+name.encode(); t=struct.pack("<I",int(ts))
    return (pub+t+eddsa.new(k,"rfc8032").sign(pub+t+app)+app).hex()
k1=ECC.generate(curve="Ed25519"); k2=ECC.generate(curve="Ed25519")
T=time.time()
for name,k,ago in (("Hilltop Hiker",k1,900),("Hilltop Mobile",k1,600),("Hilltop Hiker",k1,300),("Sparky Sue",k2,500)):
    g.learn_advert({"payload":adv(name,k,T-ago),"timestamp":T-ago,"original_path":"[]"})
k3=ECC.generate(curve="Ed25519"); g.learn_advert({"payload":adv("Sparky Sue",k3,T-200),"timestamp":T-200,"original_path":"[]"})
# airtime breakdown: channel traffic, a poller, anonymous requests, two radios
def pk(ts,path,pt,ln,pl="",radio=None):
    p={"id":os.urandom(6).hex(),"timestamp":ts,"type":pt,"route":1,"length":ln,"rssi":-100,"snr":2,"packet_hash":os.urandom(8).hex(),
       "original_path":json.dumps(path),"payload":pl}
    if radio: p["rx_radio_id"]=radio
    return p
ps=[pk(T-3000+i*40,[["A7","C4","2F"][i%3]],5,80,radio=["radio-1","radio-2"][i%2]) for i in range(60)]
ps+=[pk(T-2400+i*60,["7D"],0,30,"5AC4"+"00"*20,radio="radio-1") for i in range(30)]
ps+=[pk(T-2000+i*45+(i%4)*17,["7D"],7,60,"5A"+"AB12CD34"+"00"*40,radio="radio-1") for i in range(14)]
ps+=[pk(T-1800+i*90,["C4"],12,40) for i in range(6)]   # a kind with no name of its own (6.66.0, UTI Stage A)
for p in ps: g._kind_note(p,p["type"]); g.fg_observe(p)
import random as _r
for k in range(24):   # a day of made-up airtime by kind
    hk=str(int(T//3600*3600)-k*3600); hh=g.hist.setdefault(hk,{"m":0,"c":0,"x":0,"g":0,"a":0.0,"h":{}})
    hh["kt"]={"5":[60,_r.randint(20,60)*1000],"0":[30,_r.randint(5,25)*1000],"7":[10,(_r.randint(30,90) if 18<=k<=20 else 3)*1000],"4":[200,_r.randint(10,30)*1000],"3":[50,4000],"9":[3,800],"1":[20,6000]}
g.cfg["source_holds"]="watch"
g.source_watch["ptype:7:7D"]={"ptype":7,"hop":"7D","packets":120,"share":48,"busy":31,"label":"anonymous requests","first":T-900,"last":T-600,"times":1,"watch":True}
g.oh_adverts={"available":True,"on":False,"penalty":True,"per_hours":10.0,"burst":2,"allowed":930,"dropped":41,"penalties":1}
g._bd_cache=None
# a verified reaction in Messages
s0=int(T-400); g.heard_recent.setdefault("Public",__import__("collections").deque(maxlen=200)).append(("Canal Boat Ted","Anyone hearing me from the lock?",s0,T-400))
txt="Anyone hearing me from the lock?"
code=sg.reaction_code(txt,s0)
m.packets.append({"id":len(m.packets)+1,"timestamp":time.time(),"type":5,"payload":enc("Sparky Sue",f"@[Canal Boat Ted]👍\n{code}",sent=int(T-100)),"packet_hash":os.urandom(8).hex(),"original_path":json.dumps(["A7","2F"])})
g.poll_once()
check(any(e.reaction for e in g.events),"the demo reaction checked out")
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch()
        for scheme in ("light","dark"):
            for vp in ({"width":1280,"height":900},{"width":375,"height":800}):
                tag=f"{scheme}-{vp['width']}"
                ctx=await b.new_context(viewport=vp,color_scheme=scheme); pg=await ctx.new_page()
                errs=[]; pg.on("pageerror",lambda x:errs.append(str(x)))
                async def scan(name):
                    await pg.add_script_tag(content=AXE)
                    v=await pg.evaluate("""async()=>(await axe.run(document,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']}})).violations.map(v=>v.id+':'+v.nodes.length)""")
                    check(not v,f"{tag} {name}: axe finds nothing: {v}")
                    wide=await pg.evaluate("document.documentElement.scrollWidth>window.innerWidth+1")
                    check(not wide,f"{tag} {name}: nothing wider than the screen")
                # FloodGuard
                await pg.goto("http://127.0.0.1:18193/#/floodguard"); await pg.wait_for_timeout(1800)
                t=await pg.inner_text("#airKindSec")
                check("Requests" in t and "Anonymous requests" in t and "Channel messages" in t,f"{tag}: kinds listed")
                check("every 60 s" in t and "this repeater" in t,f"{tag}: polling to this repeater shown")
                check("AB12CD34" in t,f"{tag}: anonymous requests by key")
                check(await pg.locator("#airKindSec .donut").count()==2,f"{tag}: two doughnuts, by kind and by way in")
                check(await pg.locator("#airKindSec .worth button").count()>=1,f"{tag}: something worth a look")
                # drill into anonymous requests, then across to the repeater it came through, then back
                await pg.locator("#airKindSec .dleg button",has_text="Anonymous requests").first.click(); await pg.wait_for_timeout(400)
                d=await pg.inner_text("#airKindSec")
                check("By sender key" in d and "AB12CD34" in d and "Came in through" in d,f"{tag}: the anonymous requests drill-down")
                check(await pg.evaluate("document.activeElement&&document.activeElement.hasAttribute('data-airfocus')"),f"{tag}: focus moves to the new heading")
                check(await pg.locator("#chartAirOne svg").count()==1,f"{tag}: with its own hourly chart")
                await scan("FloodGuard drill-down")
                if SHOTS: await pg.locator("#airKindSec").screenshot(path=f"{SHOTS}/floodguard-drill-kind-{tag}.png")
                await pg.locator("#airKindSec .hbar",has_text="7D").first.click(); await pg.wait_for_timeout(400)
                d=await pg.inner_text("#airKindSec")
                check("What it carried" in d and "Through" in d,f"{tag}: across to the repeater")
                if SHOTS: await pg.locator("#airKindSec").screenshot(path=f"{SHOTS}/floodguard-drill-entry-{tag}.png")
                await pg.locator("#airKindSec .crumb button").click(); await pg.wait_for_timeout(400)
                check(await pg.locator("#airKindSec .donut").count()==2,f"{tag}: and back")
                segs=await pg.eval_on_selector_all("#chartAirKind path","s=>[...new Set(s.map(x=>x.getAttribute('class')))].sort()")
                cls={c for x in segs for c in x.split() if not c.startswith("kx")}
                check({"ak0","ak1","ak2","ak3"}<=cls and len({x for x in segs})>=7,f"{tag}: the 24-hour chart has a bar per kind: {segs}")
                leg=await pg.eval_on_selector_all("#airKindLegend button[data-fk]","s=>s.map(x=>x.textContent.trim())")
                # 6.66.0, UTI Stage A: every kind on its own, nothing summed into Other (7 kinds in the made-up day)
                check(len(leg)==7 and not any(x.strip() in ("Other","Other kinds") for x in leg),f"{tag}: every kind in the 24-hour legend, no Other: {leg}")
                # 6.67.0: nothing grey. Every kind has its own colour, the chips filter the chart, a bar opens its hour, a doughnut segment opens its kind
                fills=await pg.eval_on_selector_all("#airKindLegend button[data-fk] i.sw","s=>s.map(x=>getComputedStyle(x).backgroundColor)")
                check(len(fills)==7 and len(set(fills))==7,f"{tag}: each of the seven kinds has its own colour: {fills}")
                await pg.locator("#airKindLegend .preset",has_text="Housekeeping").click(); await pg.wait_for_timeout(300)
                hc=await pg.eval_on_selector_all("#chartAirKind path","s=>[...new Set(s.flatMap(x=>x.getAttribute('class').split(' ')))]")
                check("ak0" not in hc and await pg.get_attribute("#airKindLegend .preset:has-text('Housekeeping')","aria-pressed")=="true",f"{tag}: Housekeeping hides channel messages: {hc}")
                await pg.locator("#airKindLegend .preset",has_text="All").click(); await pg.wait_for_timeout(300)
                await pg.locator("#airKindLegend button[data-fk='adverts']").click(); await pg.wait_for_timeout(300)
                hc=await pg.eval_on_selector_all("#chartAirKind path","s=>[...new Set(s.flatMap(x=>x.getAttribute('class').split(' ')))]")
                check("ak1" not in hc and "ak0" in hc and await pg.get_attribute("#airKindLegend button[data-fk='adverts']","aria-pressed")=="false",f"{tag}: one kind switched off on its own: {hc}")
                await pg.locator("#airKindLegend .preset",has_text="All").click(); await pg.wait_for_timeout(300)
                await pg.evaluate("document.querySelector('#chartAirKind .hit[data-hr]:nth-last-of-type(3)')||0")
                await pg.evaluate("(()=>{const h=[...document.querySelectorAll('#chartAirKind .hit[data-hr]')]; h[h.length-2].dispatchEvent(new MouseEvent('click',{bubbles:true}))})()"); await pg.wait_for_timeout(300)
                check(await pg.locator("#airHour .hourbox").count()==1 and await pg.locator("#airHour .hbar").count()>=1,f"{tag}: tapping a bar opens that hour with its kinds")
                await pg.locator("#airHour .hourbox button.quiet").click(); await pg.wait_for_timeout(300)
                check(await pg.locator("#airHour .hourbox").count()==0,f"{tag}: and it closes")
                # 6.68.0: the same without a mouse, and a tap anywhere on the chart
                await pg.locator("#chartAirKind + details summary").click(); await pg.wait_for_timeout(200)
                hbtn=pg.locator("#chartAirKind + details button[data-hrbtn]")
                check(await hbtn.count()>=20,f"{tag}: the numbers table has a button for each hour: {await hbtn.count()}")
                await hbtn.nth(3).focus(); await pg.keyboard.press("Enter"); await pg.wait_for_timeout(500)
                check(await pg.locator("#airHour .hourbox").count()==1,f"{tag}: a keyboard user can open an hour")
                await pg.locator("#airHour .hourbox button.quiet").click(); await pg.wait_for_timeout(300)
                await pg.locator("#chartAirKind svg").evaluate("e=>e.scrollIntoView({block:\"center\"})"); await pg.wait_for_timeout(200)
                bx=await pg.locator("#chartAirKind svg").bounding_box()
                await pg.mouse.click(bx["x"]+bx["width"]*0.6, bx["y"]+bx["height"]*0.3); await pg.wait_for_timeout(500)
                dbg=await pg.evaluate("""([x,y])=>{ const e=document.elementFromPoint(x,y); return e?e.tagName+'.'+(e.getAttribute('class')||'')+' in '+(e.closest('#chartAirKind')?'chart':'other'):'none'; }""",[bx["x"]+bx["width"]*0.6, bx["y"]+bx["height"]*0.3])
                check(await pg.locator("#airHour .hourbox").count()==1,f"{tag}: a tap just above the bars still picks the nearest hour: {dbg}")
                await pg.locator("#airHour .hourbox button.quiet").click(); await pg.wait_for_timeout(300)
                await pg.locator("#chartAirKind + details summary").click()
                box=await pg.locator("#airKindSec .donut[data-dn=kind]").bounding_box()
                import math
                R=box["width"]/2; a=2*math.pi*0.01
                await pg.evaluate("document.querySelector('#airKindSec .donut[data-dn=kind]').scrollIntoView({block:'center'})"); await pg.wait_for_timeout(200)
                box=await pg.locator("#airKindSec .donut[data-dn=kind]").bounding_box()
                await pg.mouse.click(box["x"]+R+R*0.8*math.sin(a),box["y"]+R-R*0.8*math.cos(a)); await pg.wait_for_timeout(500)
                check("Came in through" in await pg.inner_text("#airKindSec") and await pg.locator("#airKindSec h3.sub").count()==1,f"{tag}: tapping a doughnut segment opens that kind")
                await pg.locator("#airKindSec .crumb button").click(); await pg.wait_for_timeout(400)
                # the rest of the ways in sit in one labelled slice that opens a full list
                await pg.evaluate("""(()=>{const f=JSON.parse(JSON.stringify(AIRFG)); const e=f.breakdown.entry[0]; f.breakdown.entry=[]; let left=60;
                  for(let i=0;i<12;i++){ const sh=i<8?5:Math.floor(20/4); f.breakdown.entry.push(Object.assign({},e,{hop:'E'+i,share:sh,main:'adverts',mix:[{name:'adverts',share:100}]})); }
                  f.breakdown.entry_total=20; AIRV=null; renderAirBreakdown(f,true); })()"""); await pg.wait_for_timeout(300)
                wl=await pg.eval_on_selector_all("#airKindSec .drill2 > div:nth-child(2) .dleg > *","s=>s.map(x=>x.textContent)")
                check(any("12 other ways in" in x for x in wl) and not any(x.strip().startswith("Others") for x in wl),f"{tag}: the rest of the ways in are counted, not just called Others: {wl}")
                await pg.locator("#airKindSec .dleg button",has_text="other ways in").click(); await pg.wait_for_timeout(400)
                check("All ways in" in await pg.inner_text("#airKindSec") and await pg.locator("#airKindSec .hbar").count()==12,f"{tag}: and opens a list of every way in")
                await pg.locator("#airKindSec .crumb button").click(); await pg.wait_for_timeout(300)
                await pg.evaluate("renderAirBreakdown(AIRFG,true)")
                dl=await pg.eval_on_selector_all("#airKindSec .drill2 > div:first-child .dleg > *","s=>s.map(x=>x.textContent)")
                check(not any("Other kinds" in x for x in dl) and any("Type 12" in x for x in dl),f"{tag}: the hour's doughnut lists each kind, an unnamed one as its type, no Other kinds: {dl}")
                await pg.locator("#airKindSec .dleg button",has_text="Type 12").first.click(); await pg.wait_for_timeout(400)
                d=await pg.inner_text("#airKindSec")
                check("Came in through" in d and "C4" in d,f"{tag}: and it opens like any other kind")
                await pg.locator("#airKindSec .crumb button").click(); await pg.wait_for_timeout(400)
                check("Shares are rounded" in t,f"{tag}: the rounding limit is said")
                heads=await pg.eval_on_selector_all("#chartAirKind + details th","s=>s.map(x=>x.textContent)")
                check(len(heads)==1+len(leg),f"{tag}: a table column per legend entry: {heads} {leg}")
                check("By radio" in t and "radio-2" in t,f"{tag}: two radios shown")
                check("would hold" in t,f"{tag}: the watch-only congestion hold shown")
                check(await pg.get_attribute("#ohAdvSec","hidden") is None and "stopped 41" in await pg.text_content("#ohAdvSec") and await pg.locator("#fgSetSec #ohAdvSec").count()==1,f"{tag}: openHop's advert limit, with FloodGuard's settings")
                await scan("FloodGuard")
                if SHOTS: await pg.locator("#airKindSec").screenshot(path=f"{SHOTS}/floodguard-airtime-{tag}.png")
                if SHOTS and await pg.is_visible("#ohAdvSec"): await pg.locator("#ohAdvSec").screenshot(path=f"{SHOTS}/floodguard-advertlimit-{tag}.png")
                # 6.68.0: every chart with more than one series has the same struck-through chips
                for sel,svg in (("#floodLegend","#chartFlood"),("#legAir","#chartAir"),("#legJam","#chartJam")):
                    chips=pg.locator(f"{sel} button.fk")
                    if await chips.count()<2 or not await pg.is_visible(svg): continue
                    before=await pg.locator(f"{svg} path").count()
                    k=await chips.first.get_attribute("data-k")
                    await chips.first.click(); await pg.wait_for_timeout(300)
                    c1=pg.locator(f"{sel} button.fk[data-k='{k}']")
                    deco=await c1.locator(".nm").evaluate("e=>getComputedStyle(e).textDecorationLine")
                    check(await c1.get_attribute("aria-pressed")=="false" and "line-through" in deco,f"{tag}: {sel} chip turns off and is struck through")
                    check(await pg.locator(f"{svg} path.{k}").count()==0,f"{tag}: {sel} hides that series in the chart")
                    await scan("chips off "+sel)
                    await pg.locator(f"{sel} button.fk[data-k='{k}']").click(); await pg.wait_for_timeout(300)
                    check(await pg.locator(f"{svg} path").count()==before,f"{tag}: {sel} chip brings it back")
                await pg.goto("http://127.0.0.1:18193/#/"); await pg.wait_for_timeout(1500)
                if await pg.is_visible("#chart24") and await pg.locator("#leg24 button.fk").count()>=2:
                    n0=await pg.locator("#chart24 path").count()
                    await pg.locator("#leg24 button.fk").nth(1).click(); await pg.wait_for_timeout(300)
                    check(await pg.locator("#leg24 button.fk[aria-pressed=false]").count()==1 and await pg.locator("#leg7 button.fk[aria-pressed=false]").count()==1,f"{tag}: the 24 hour and 7 day spam charts share one set of chips")
                    check(await pg.locator("#chart24 path").count()<=n0,f"{tag}: the Overview chart responds to the chips")
                    await scan("overview chips")
                else:
                    check(True,"overview chart not shown in this fixture")
                # People
                await pg.goto("http://127.0.0.1:18193/#/people"); await pg.wait_for_timeout(1500)
                # 6.67.0: a row in Most held opens the messages behind it
                mh=pg.locator("#mostHeld button[data-msgs]")
                check(await pg.locator("#mostHeld td.lead-cell").count()==await mh.count(),f"{tag}: every Most held row has a Messages button")
                if await mh.count():
                    await mh.first.click(); await pg.wait_for_timeout(1500)
                    check("#/messages" in pg.url and "From" in await pg.inner_text("#qFilters"),f"{tag}: it opens Messages filtered to that name: {pg.url}")
                    await pg.goto("http://127.0.0.1:18193/#/people"); await pg.wait_for_timeout(1500)
                await pg.click("#pplMoreChips summary"); await pg.wait_for_timeout(200)
                chip=pg.locator("#pplChips button",has_text="Changes name")
                check(await chip.count()==1,f"{tag}: Changes name filter offered")
                await chip.first.click(); await pg.wait_for_timeout(1200)
                names=await pg.eval_on_selector_all("#pplList details summary .what","s=>s.map(x=>x.firstChild.textContent)")
                check(names==["Hilltop Hiker"],f"{tag}: a name whose device changed name (the other name was never heard on a channel): {names}")
                await pg.click("#pplList details summary"); await pg.wait_for_timeout(300)
                body=await pg.inner_text("#pplList")
                check("Also called" in body and "Hilltop Mobile" in body,f"{tag}: Also called shown")
                await scan("People")
                if SHOTS: await pg.locator("#pplSec").screenshot(path=f"{SHOTS}/people-changes-name-{tag}.png")
                await pg.locator("#pplChips button",has_text="Active").first.click(); await pg.wait_for_timeout(1000)
                await pg.fill("#pplFind","Sparky"); await pg.wait_for_timeout(1500)
                check("more than one device" in await pg.inner_text("#pplList"),f"{tag}: a name two devices use is tagged")
                # Messages
                await pg.goto("http://127.0.0.1:18193/#/messages"); await pg.wait_for_timeout(1500)
                allm=pg.locator("#qChips button, .q-chips button",has_text="All")
                if await allm.count(): await allm.first.click(); await pg.wait_for_timeout(1200)
                q=await pg.inner_text("#qList")
                check("Reacted 👍 to Canal Boat Ted" in q,f"{tag}: a reaction reads as one in Messages")
                await scan("Messages")
                if SHOTS: await pg.locator("#qList").screenshot(path=f"{SHOTS}/messages-reaction-{tag}.png")
                # Health
                await pg.goto("http://127.0.0.1:18193/#/health"); await pg.wait_for_timeout(1500)
                await pg.evaluate("document.body.classList.add('advanced')"); await pg.wait_for_timeout(200)
                h=await pg.inner_text("#hStatsAdv")
                check("Rules last sent to openHop" in h and "Evidence log" in h and "Messages you let through this week" in h,f"{tag}: new Health readings")
                await scan("Health")
                if SHOTS: await pg.locator("#hStatsAdv").screenshot(path=f"{SHOTS}/health-readings-{tag}.png")
                check(not errs,f"{tag}: no script errors: {errs[:2]}")
                await ctx.close()
        await b.close()
asyncio.run(main())
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
