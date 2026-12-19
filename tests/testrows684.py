# 6.84.0: a list row with a long right-hand note keeps its left-hand text readable at every width (it once shrank to nothing
# and broke one letter per line). Made-up text.
import re, os
from playwright.sync_api import sync_playwright
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
ui = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ui.html")).read()
css = re.findall(r"<style[^>]*>(.*?)</style>", ui, re.S)[0]
li = ('<li><span class="what">Channel message, channel tag B (contents encrypted)</span><span class="why">7 h ago, 27 min after it first '
      'passed, came in via C7, the same way as before, 59 hops (a very long route, possibly a damaged or made-up path)</span></li>')
with sync_playwright() as p:
    b = p.chromium.launch()
    for w in (320, 375, 600, 700, 1000, 1280):
        pg = b.new_page(viewport={"width": w + 20, "height": 600})
        pg.set_content(f"<style>{css}</style><div style='width:{w}px'><ul class=rows>{li}</ul></div>")
        r = pg.evaluate("(()=>{const x=document.querySelector('.what').getBoundingClientRect();return [x.width,x.height]})()")
        check(r[0] >= 150 and r[1] < 90, f"R1 left text readable at {w}px {r}")
        pg.close()
    b.close()
print(f"{ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
