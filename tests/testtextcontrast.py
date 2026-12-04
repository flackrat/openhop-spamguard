# Every colour scheme, every main page: no visible text is harder to read than 4.5:1 (3:1 for large text) against what is
# really behind it. The background is read from a screenshot taken with all text hidden, so gradients and images count.
import sys, re, os, asyncio, base64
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
WIDTH=int(os.environ.get("SG_WIDTH","1280"))   # 6.63.0: the same pass can be run at phone width
ONLY=os.environ.get("SG_ONLY")
if ONLY: NAMES=[n for n in NAMES if n in ONLY.split(",")]
READ="""async ([b64,pts])=>{const im=new Image(); im.src='data:image/png;base64,'+b64; await im.decode();
 const c=document.createElement('canvas'); c.width=im.width; c.height=im.height; const x=c.getContext('2d',{willReadFrequently:true}); x.drawImage(im,0,0);
 const out=[]; for(const [px,py] of pts){const d=x.getImageData(Math.min(im.width-1,px),Math.min(im.height-1,py),1,1).data; out.push([d[0],d[1],d[2]])} return out}"""
def lum(c):
    f=lambda v:(v/255/12.92) if v/255<=0.03928 else (((v/255+0.055)/1.055)**2.4)
    return 0.2126*f(c[0])+0.7152*f(c[1])+0.0722*f(c[2])
def ratio(a,b):
    la,lb=lum(a),lum(b); hi,lo=max(la,lb),min(la,lb); return (hi+0.05)/(lo+0.05)
JS="""()=>{const out=[];const W=document.documentElement;
 const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
 let n; while((n=walker.nextNode())){
  const t=n.textContent.trim(); if(!t) continue; const el=n.parentElement; if(!el) continue;
  if(el.closest('script,style,noscript,[hidden],[aria-hidden=true],svg,canvas,option')) continue;
  const cs=getComputedStyle(el); if(cs.visibility==='hidden'||cs.display==='none'||parseFloat(cs.opacity)===0) continue;
  let hid=false; for(let p=el;p;p=p.parentElement){const s=getComputedStyle(p); if(s.display==='none'||s.visibility==='hidden'||parseFloat(s.opacity)===0){hid=true;break}} if(hid) continue;
  const dt=el.closest('details'); if(dt&&!dt.open&&!el.closest('summary')) continue;
  if(el.matches(':disabled')||el.closest('[disabled],[aria-disabled=true]')) continue;
  const r=document.createRange(); r.selectNodeContents(n); const b=r.getBoundingClientRect(); if(b.width<2||b.height<2) continue;
  let clipped=false; for(let p=el.parentElement;p&&p!==document.body;p=p.parentElement){const o=getComputedStyle(p); if(o.overflowX!=='visible'||o.overflowY!=='visible'){const c=p.getBoundingClientRect(); if(b.right<=c.left+1||b.left>=c.right-1||b.bottom<=c.top+1||b.top>=c.bottom-1||b.left<c.left-1||b.right>c.right+1||b.top<c.top-1||b.bottom>c.bottom+1){clipped=true;break}}} if(clipped) continue;
  const col=cs.color.match(/[\\d.]+/g).map(Number); if(cs.color.startsWith('color(')){for(let i=0;i<3;i++)col[i]=col[i]*255} let op=1; for(let p=el;p;p=p.parentElement){op*=parseFloat(getComputedStyle(p).opacity)}
  const pc=v=>{const m=v.match(/[\\d.]+/g).map(Number); if(v.startsWith('color(')){for(let i=0;i<3;i++)m[i]*=255} if(m.length<4)m.push(1); return m};
  let layers=[],grad=false,opaque=false; for(let p=el;p;p=p.parentElement){const q=getComputedStyle(p); if(q.backgroundImage!=='none'){grad=true} const c=pc(q.backgroundColor); if(c[3]>0){layers.push(c); if(c[3]>=1){opaque=true;break}} if(grad)break}
  let bg=[255,255,255]; if(!grad){for(let i=layers.length-1;i>=0;i--){const c=layers[i];bg=[0,1,2].map(k=>c[k]*c[3]+bg[k]*(1-c[3]))}}
  const cx=Math.min(innerWidth-1,Math.max(0,b.left+b.width/2)),cy=Math.min(innerHeight-1,Math.max(0,b.top+b.height/2)); const top=document.elementFromPoint(cx,cy); const covered=!!top&&!(el.contains(top)||top.contains(el));
  out.push({cover:covered?(top.tagName+'.'+(top.className&&top.className.baseVal===undefined?top.className:'')):'',bg:bg,grad:grad,t:t.slice(0,40),x:b.left+scrollX,y:b.top+scrollY,w:b.width,h:b.height,c:col,a:(col[3]===undefined?1:col[3])*op,fs:parseFloat(cs.fontSize),fw:parseInt(cs.fontWeight)||400,tag:el.tagName.toLowerCase()+(el.className&&typeof el.className==='string'?'.'+el.className.split(' ')[0]:'')});
 } return out}"""
HIDE="*,*::before,*::after,*::marker{color:transparent!important;text-shadow:none!important;-webkit-text-fill-color:transparent!important;caret-color:transparent!important}input::placeholder{color:transparent!important}svg text{fill:transparent!important}"
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch()
        for name in NAMES:
            ctx=await b.new_context(viewport={"width":WIDTH,"height":900}); pg=await ctx.new_page()
            await pg.add_init_script("localStorage.setItem('sgtheme',%r);localStorage.setItem('sgmotion','off')"%name)
            await pg.add_init_script("document.addEventListener('DOMContentLoaded',()=>{const s=document.createElement('style');s.textContent='*,*::before,*::after{animation:none!important;transition:none!important}';document.head.appendChild(s)})")
            await pg.goto("http://127.0.0.1:18171/"); await pg.wait_for_timeout(600)
            bad=[]
            px=await ctx.new_page()
            for pgname in PAGES:
                await pg.evaluate("location.hash=%r"%pgname); await pg.wait_for_timeout(350)
                for _ in range(3):
                    h=await pg.evaluate("document.documentElement.scrollHeight")
                    await pg.set_viewport_size({"width":WIDTH,"height":min(max(h,900),8000)}); await pg.wait_for_timeout(150)
                await pg.wait_for_timeout(800)
                items=await pg.evaluate(JS)
                st=await pg.add_style_tag(content=HIDE)
                await pg.wait_for_timeout(150)
                shot=base64.b64encode(await pg.screenshot(full_page=False)).decode()
                after=await pg.evaluate(JS)
                key=lambda i:(i["t"],i["tag"])
                still={}
                for i in after: still.setdefault(key(i),[]).append((round(i["x"]),round(i["y"])))
                items=[i for i in items if (round(i["x"]),round(i["y"])) in still.get(key(i),[])]
                await pg.evaluate("e=>e.remove()",st)
                todo=[]
                for it in items:
                    if it["a"]<0.05 or it["cover"]: continue
                    x0,y0=max(0,int(it["x"])),max(0,int(it["y"])); x1,y1=int(it["x"]+it["w"]),int(it["y"]+it["h"])
                    if x1<=x0 or y1<=y0: continue
                    pts=[] if not it["grad"] else [(x,y) for x in range(x0,x1,max(1,(x1-x0)//12)) for y in range(y0,y1,max(1,(y1-y0)//4))]
                    todo.append((it,pts))
                allpts=[p for _,pts in todo for p in pts]
                got=await px.evaluate(READ,[shot,allpts]) if allpts else []
                k=0
                for it,pts in todo:
                    px_=[tuple(c) for c in got[k:k+len(pts)]]; k+=len(pts)
                    if not it["grad"]: px_=[tuple(it["bg"])]
                    fg=[c for c in it["c"][:3]]; a=it["a"]
                    rs=[]
                    for bg in px_:
                        eff=[fg[i]*a+bg[i]*(1-a) for i in range(3)]
                        rs.append((ratio(eff,bg),bg))
                    rs.sort(key=lambda z:z[0]); worst,wbg=rs[int(0.15*len(rs))]   # ignore the worst 15%: thin grid lines and edges
                    big=it["fs"]>=24 or (it["fs"]>=18.66 and it["fw"]>=700)
                    need=3.0 if big else 4.5
                    if worst<need-0.05: bad.append((pgname,it["t"],it["tag"],round(worst,2),need,(int(it["x"]),int(it["y"])),tuple(int(v) for v in fg),wbg))
            seen=set(); uniq=[]
            for x in bad:
                k=(x[1],x[2])
                if k not in seen: seen.add(k); uniq.append(x)
            check(not uniq,f"{name}: all text readable ({len(uniq)} problems) {uniq[:6]}")
            await ctx.close()
        await b.close()
asyncio.run(main())
srv.shutdown()
print(f"{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
