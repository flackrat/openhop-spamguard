import json, asyncio, time, os
from playwright.async_api import async_playwright
REPO=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UI=open(os.path.join(REPO,'ui.html')).read()
LF=os.environ.get('LEAFLET_DIST', os.path.join(REPO,'tests','.leaflet','node_modules','leaflet','dist'))+'/'
now=time.time()
# Spam sources map layout: scales to the window, side panel instead of popups, calm by default. Made-up names and places.
def ent(name,lat,lon,d7,exact,blocked=False,codes=("98",)): return {"key":name*8,"name":name,"lat":lat,"lon":lon,"code":codes[0],"d1":d7,"d7":d7,"exact":exact,"codes":list(codes),"last":now,"blocked":blocked,"typical_before":1}
cands=[{"name":f"Hill {i}","lat":39.0+i*0.05,"lon":-96.8+i*0.05,"next":i==0,"loc":({"state":"steady","days":21,"ts":now-21*86400} if i==0 else {"state":"moved","km":120,"ts":now-86400} if i==1 else None),"late":i==2} for i in range(8)]
cands[3]["lat"]=None; cands[3]["lon"]=None
ents=[dict(ent("Hidden",39.07,-96.79,31,31),kind="id",shared={"others":9,"unlocated":1},attribution={"state":"ambiguous","why":"x","code":"98","candidates":["Hill 0"],"cands":cands,"cands_total":10}),
      dict(ent("Sure",39.2,-95.2,24,24,codes=("4C",)),kind="id",shared={"others":0,"unlocated":0},attribution={"state":"confirmed","why":"x","code":"4C","candidates":[]},loc={"state":"steady","days":9,"ts":now-9*86400}),
      dict(ent("Tiny",39.4,-95.0,2,2,codes=("7A",)),kind="id",shared={"others":0,"unlocated":0},attribution={"state":"confirmed","why":"x","code":"7A","candidates":[]})]
st={"version":"6.65.1","metrics":{"d1":{},"d7":{"m":1,"spam":57},"hourly":[],"daily":[],"by_hour":[],"sources":[{"hop":"98","d7":57,"d1":57,"last":now,"blocked":False,"allowed":False,"candidates":[],"likely":None}],
 "entries":ents,"unplaced":{"d1":0,"d7":0},"me":{"name":"Me","lat":39.46,"lon":-95.97},"radio_known":True,"map_directory":True,"public_repeaters":4000,"public_error":None,"since":now-86400*7}}
fails=[]
def check(ok,msg):
    print(("ok   " if ok else "FAIL ")+msg)
    if not ok: fails.append(msg)
async def run(pw,w,h):
    b=await pw.chromium.launch(); pg=await b.new_page(viewport={"width":w,"height":h})
    errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
    async def hd(route):
      u=route.request.url
      if u.endswith("/status"): return await route.fulfill(json=st)
      if "leaflet.js" in u: return await route.fulfill(path=LF+"leaflet.js",content_type="application/javascript")
      if "leaflet.css" in u: return await route.fulfill(path=LF+"leaflet.css",content_type="text/css")
      if "tile.openstreetmap" in u: return await route.fulfill(status=204)
      if u.startswith("http://sg.test/"): return await route.fulfill(body=UI,content_type="text/html")
      await route.fulfill(json={})
    await pg.route("**/*",hd)
    await pg.goto("http://sg.test/#/sources"); await pg.wait_for_timeout(3500)
    await pg.evaluate("renderSources(S)"); await pg.wait_for_timeout(800)
    tag=f"{w}px: "
    box=await pg.evaluate("(()=>{const r=document.querySelector('#mapBox').getBoundingClientRect();return [r.width,r.height]})()")
    check(box[1]>=min(380,h*0.4) and box[1]<=h,tag+f"the map is sized to the window ({box})")
    check(not await pg.evaluate("document.documentElement.scrollWidth>document.documentElement.clientWidth+1"),tag+"no sideways scroll")
    side=await pg.evaluate("(()=>{const m=document.querySelector('#mapBox').getBoundingClientRect(),s=document.querySelector('#mapSide').getBoundingClientRect();return [s.left>=m.right-2, s.top>=m.bottom-2]})()")
    check(side[0] if w>900 else side[1],tag+"the list sits beside the map on a wide screen and under it on a narrow one")
    check(await pg.evaluate("!document.querySelector('.map-keybox').open"),tag+"the key is folded by default")
    check(await pg.evaluate("document.querySelectorAll('#mapRail button').length")==3,tag+"every place is a row in the list")
    check(await pg.evaluate("[...document.querySelectorAll('.map-lbl')].length")<=4,tag+"only the biggest few places carry a name on the map")
    check(await pg.evaluate("(()=>{let n=0;MAPLAYER.eachLayer(l=>{if(l instanceof L.Circle)n++});return n})()")==0,tag+"no sender-area circles at rest")
    check(await pg.evaluate("document.querySelector('#mapPanel').hidden"),tag+"no panel until something is chosen")
    # choose the ambiguous row
    await pg.click("#mapRail button[data-i='0']"); await pg.wait_for_timeout(600)
    pt=await pg.evaluate("document.querySelector('#mapPanelBody').innerText")
    check(not await pg.evaluate("document.querySelector('#mapPanel').hidden") and await pg.evaluate("document.querySelector('#mapRail').hidden"),tag+"choosing a row shows the panel in place of the list")
    check("Showing 8 of 10 repeaters" in pt and "1 of those has no position" in pt,tag+"the panel says when fewer candidates are shown than exist")
    check("Advertised location steady for 21 days" in pt and "Advertised location changed 120 km" in pt,tag+"location notes appear on the candidates")
    check("Seen next to the repeaters the spam was handed to" in pt and "First heard after this spam" in pt,tag+"evidence tags appear")
    check("Most support" not in pt,tag+"no ranking while the experimental setting is off")
    check("is the source" not in pt.lower() and "first repeater to pass the spam on" not in pt,tag+"no source named for an ambiguous code")
    await pg.click("#mapPanelBack"); await pg.wait_for_timeout(300)
    check(await pg.evaluate("document.querySelector('#mapPanel').hidden")and not await pg.evaluate("document.querySelector('#mapRail').hidden"),tag+"Back returns to the list")
    # a confirmed place
    await pg.click("#mapRail button[data-i='1']"); await pg.wait_for_timeout(600)
    pt2=await pg.evaluate("document.querySelector('#mapPanelBody').innerText")
    check("steady for 9 days" in pt2,tag+"a place's panel carries its location note")
    check(await pg.evaluate("(()=>{let n=0;MAPLAYER.eachLayer(l=>{if(l instanceof L.Circle)n++});return n})()")==1,tag+"choosing a place draws only its own area")
    await pg.keyboard.press("Escape"); await pg.wait_for_timeout(300)
    check(not errs,tag+"no page errors "+str(errs))
    await b.close()
async def main():
    async with async_playwright() as pw:
        await run(pw,1440,900); await run(pw,390,844)
asyncio.run(main())
print(f"{len(fails)} failed" if fails else "all passed")
assert not fails
