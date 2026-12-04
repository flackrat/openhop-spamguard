import json, asyncio, time
from playwright.async_api import async_playwright
import os
REPO=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UI=open(os.path.join(REPO,'ui.html')).read()
LF=os.environ.get('LEAFLET_DIST', os.path.join(REPO,'tests','.leaflet','node_modules','leaflet','dist'))+'/'
now=time.time()
def ent(name,lat,lon,d7,exact,blocked=False,codes=("98",)): return {"key":name*8,"name":name,"lat":lat,"lon":lon,"code":codes[0],"d1":d7,"d7":d7,"exact":exact,"codes":list(codes),"last":now,"blocked":blocked,"typical_before":1}
# Confidence pins: "Shared" uses a code two other repeaters heard here also use (one with no location),
# "Unique" is the only repeater heard with its code. All names and places made up.
ents=[dict(ent("Innocent",39.07,-96.79,12,12,False),kind="id",shared={"others":2,"unlocated":0},
            attribution={"state":"ambiguous","why":"3 repeaters heard here use this code and the route does not tell them apart.","code":"98","candidates":["Innocent","Hill B"],
              "cands":[{"name":"Innocent","lat":39.07,"lon":-96.79,"next":False},{"name":"Hill B","lat":39.5,"lon":-95.6,"next":False}],"cands_total":3}),
      dict(ent("Sure",39.2,-95.2,8,8,codes=("4C",)),kind="id",shared={"others":0,"unlocated":0},
            attribution={"state":"confirmed","why":"The repeater after it agrees.","code":"4C","candidates":[]})]
st={"version":"5.13.3","metrics":{"d1":{},"d7":{"m":1,"spam":53},"hourly":[],"daily":[],"by_hour":[],"sources":[{"hop":"98","d7":53,"d1":53,"last":now,"blocked":False,"allowed":False,"candidates":[],"likely":None}],
 "entries":ents,"unplaced":{"d1":2,"d7":2},"me":{"name":"Me","lat":39.46,"lon":-95.97},"radio_known":True,"map_directory":True,"public_repeaters":4000,"public_error":None,"since":now-86400*7}}
async def main():
  async with async_playwright() as p:
    b=await p.chromium.launch(); pg=await b.new_page(viewport={"width":420,"height":900})
    errs=[]; pg.on("pageerror",lambda e:errs.append(str(e)))
    async def h(route):
      u=route.request.url
      if u.endswith("/status"): return await route.fulfill(json=st)
      if "leaflet.js" in u: return await route.fulfill(path=LF+"leaflet.js",content_type="application/javascript")
      if "leaflet.css" in u: return await route.fulfill(path=LF+"leaflet.css",content_type="text/css")
      if "tile.openstreetmap" in u: return await route.fulfill(status=204)
      if u.startswith("http://sg.test/"): return await route.fulfill(body=UI,content_type="text/html")
      await route.fulfill(json={})
    await pg.route("**/*",h)
    await pg.goto("http://sg.test/#/sources"); await pg.wait_for_timeout(4000)
    async def state():
      return await pg.evaluate("[document.querySelectorAll('#mapBox path.leaflet-interactive').length, document.querySelector('#mapNote').textContent, document.querySelector('#mapGuess').checked]")
    await pg.evaluate("renderSources(S)"); await pg.wait_for_timeout(800)
    n_int, note, _ = await state()
    n_all = await pg.evaluate("document.querySelectorAll('#mapBox path').length")
    async def popup(name):
      await pg.evaluate(f"MAPLAYER.eachLayer(l=>{{if(l.getPopup&&l.getPopup()&&l.getPopup().getContent().includes('<b>{name}</b>'))l.openPopup()}})")
      await pg.wait_for_timeout(400)
      return await pg.evaluate("(document.querySelector('.leaflet-popup-content')||{}).innerText")
    labels = await pg.evaluate("[...document.querySelectorAll('#mapBox path.leaflet-interactive')].map(p=>p.getAttribute('aria-label')||'')")
    rows = await pg.evaluate("[...document.querySelectorAll('td.lead-cell')].map(t=>t.innerText)")
    key = await pg.evaluate("document.querySelector('#mapKey').innerText")
    amb_pop = await popup("Innocent")
    sure_pop = await popup("Sure")
    print(labels, rows, key, amb_pop, sure_pop, errs, sep="\n")
    checks = [
      (sum(1 for l in labels if l.startswith("Possible source, not blamed"))==2, "both candidates are drawn as possible sources, not blamed"),
      (not any("Innocent" in l and not l.startswith("Possible source") for l in labels), "no marker names the selected repeater as the source"),
      (any("Sure" in l for l in labels), "a confirmed entry is still drawn as before"),
      (not any("Innocent" in r for r in rows), "the table does not name or link the selected repeater"),
      (any("Code 98" in r and "none named" in r for r in rows), "the table says the code is shared and names none"),
      ("Possible, not blamed" in amb_pop and "cannot say which one" in amb_pop, "the candidate popup says it is only possible"),
      ("first repeater to pass the spam on" not in amb_pop, "no certain wording in the ambiguous popup"),
      ("Possible source, not blamed" in key, "the legend explains the grey ring"),
      (not errs, "no page errors"),
    ]
    bad = [m for c, m in checks if not c]
    for m in bad: print("FAIL", m)
    print(f"{len(checks)-len(bad)} passed, {len(bad)} failed")
    assert not bad
asyncio.run(main())
