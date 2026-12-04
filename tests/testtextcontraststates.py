# 6.64.0 (widened in 6.65.0 to Spam sources, Health, chosen and open controls): the contrast pass for the states testtextcontrast.py does not see: hovered, keyboard-focused and pressed
# buttons, links, tabs and summaries, in every colour scheme at phone width. Text must keep 4.5:1 (3:1 for large text)
# against the solid colour behind it. Elements sitting on a gradient or image are counted and skipped (the resting
# test covers those from a screenshot).
import sys, re, os, asyncio
exec(open("demo_setup.py").read())
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
ui=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","ui.html")).read()
NAMES=sorted(set(re.findall(r'<button data-v="([a-z]+)">',"".join(re.findall(r'data-opt="theme">(?:<button data-v="[a-z]+">[^<]*</button>)+',ui)))))
check(len(NAMES)>=29,f"all colour choices found: {len(NAMES)}")
ONLY=os.environ.get("SG_ONLY")
if ONLY: NAMES=[n for n in NAMES if n in ONLY.split(",")]
WIDTH=int(os.environ.get("SG_WIDTH","390"))
PAGES=["#/","#/messages","#/people","#/blocks","#/settings","#/sources","#/health"]
PICK="""()=>{const seen=new Set(),out=[];document.querySelectorAll('button,a[href],summary,[role=tab],[role=button],label.chip,.seg button').forEach((el,i)=>{
 if(el.disabled||el.closest('[hidden],[aria-hidden=true]')) return; const r=el.getBoundingClientRect(); if(r.width<8||r.height<8) return;
 const t=(el.innerText||'').trim(); if(!t) return; const sig=el.tagName+'.'+(el.className||'')+'.'+(el.getAttribute('role')||'')+'.'+(el.getAttribute('aria-pressed')||'')+'.'+(el.getAttribute('aria-expanded')||'');
 if(seen.has(sig)) return; seen.add(sig); el.setAttribute('data-sgi',String(out.length)); out.push({i:out.length,t:t.slice(0,30),sig:sig})}); return out.slice(0,16)}"""
MEASURE="""(i)=>{const el=document.querySelector('[data-sgi="'+i+'"]'); if(!el) return null; const cs=getComputedStyle(el);
 const pc=v=>{const m=v.match(/[\\d.]+/g).map(Number); if(v.startsWith('color(')){for(let k=0;k<3;k++)m[k]*=255} if(m.length<4)m.push(1); return m};
 let grad=false,layers=[]; for(let p=el;p;p=p.parentElement){const q=getComputedStyle(p); if(q.backgroundImage!=='none'){grad=true;break} const c=pc(q.backgroundColor); if(c[3]>0){layers.push(c); if(c[3]>=1) break}}
 if(grad) return {skip:true};
 let bg=[255,255,255]; for(let k=layers.length-1;k>=0;k--){const c=layers[k]; bg=[0,1,2].map(j=>c[j]*c[3]+bg[j]*(1-c[3]))}
 const fg=pc(cs.color); const fgc=[0,1,2].map(j=>fg[j]*fg[3]+bg[j]*(1-fg[3]));
 return {bg:bg,fg:fgc,size:parseFloat(cs.fontSize),bold:parseInt(cs.fontWeight)>=700,t:(el.innerText||'').trim().slice(0,30)}}"""
def lum(c):
    f=lambda v:(v/255/12.92) if v/255<=0.03928 else (((v/255+0.055)/1.055)**2.4)
    return 0.2126*f(c[0])+0.7152*f(c[1])+0.0722*f(c[2])
def ratio(a,b):
    la,lb=lum(a),lum(b); hi,lo=max(la,lb),min(la,lb); return (hi+0.05)/(lo+0.05)
async def main():
    global ok,fail
    async with async_playwright() as p:
        b=await p.chromium.launch(); checked=skipped=0; per=[]
        for name in NAMES:
            ctx=await b.new_context(viewport={"width":WIDTH,"height":900}); pg=await ctx.new_page()
            await pg.add_init_script("localStorage.setItem('sgtheme',%r);localStorage.setItem('sgmotion','off')"%name)
            await pg.add_init_script("document.addEventListener('DOMContentLoaded',()=>{const s=document.createElement('style');s.textContent='*,*::before,*::after{animation:none!important;transition:none!important}';document.head.appendChild(s)})")
            await pg.goto("http://127.0.0.1:18171/"); await pg.wait_for_timeout(600)
            bad=[]
            for pgname in PAGES:
                await pg.evaluate("location.hash=%r"%pgname); await pg.wait_for_timeout(500)
                items=await pg.evaluate(PICK)
                for it in items:
                    sel='[data-sgi="%d"]'%it["i"]
                    for state in ("hover","focus","pressed"):
                        try:
                            await pg.evaluate("i=>document.querySelector('[data-sgi=\"'+i+'\"]').scrollIntoView({block:'center'})",it["i"])
                            if state=="hover": await pg.hover(sel,timeout=800,force=True)
                            elif state=="focus": await pg.focus(sel,timeout=800)
                            else:
                                await pg.hover(sel,timeout=800,force=True); await pg.mouse.down()
                            m=await pg.evaluate(MEASURE,it["i"])
                        except Exception:
                            m=None
                        finally:
                            try: await pg.mouse.up()
                            except Exception: pass
                            try: await pg.evaluate("document.activeElement&&document.activeElement.blur&&document.activeElement.blur()"); await pg.mouse.move(0,0)
                            except Exception: pass
                        if not m: continue
                        if m.get("skip"): skipped+=1; continue
                        checked+=1
                        need=3.0 if (m["size"]>=24 or (m["size"]>=18.66 and m["bold"])) else 4.5
                        r=ratio(m["fg"],m["bg"])
                        if r<need: bad.append(f"{pgname} {state} '{m['t']}' {r:.2f}<{need}")
            per.append(checked)
            print(name,len(bad),checked,flush=True)
            check(not bad,f"{name}: {len(bad)} low-contrast states, e.g. {bad[:3]}")
            await ctx.close()
        check(checked>=15*len(NAMES),f"enough states were measured ({checked}, {skipped} on gradients skipped)")
        await b.close()
asyncio.run(main())
srv.shutdown()
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
