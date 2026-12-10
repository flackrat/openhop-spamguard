# 6.70.0: the Health line for repeater adverts never says signatures are checked unless they are. The real expression from
# the page is run in Node for each state the server can report (checked, switched off, unavailable, missing).
import os, re, subprocess, json, sys
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
ui = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ui.html")).read()
i = ui.index('st("Repeater adverts",') + len('st("Repeater adverts",')
j = ui.index('))+\n      st("Saving what it learnt"', i) + 1
expr = ui[i:j]
js = "const fmtN=n=>String(n);function f(d){return " + expr + "}\nconst cases=" + json.dumps({
    "checked": {"advert_check": {"on": True, "state": "on", "ignored": 0}},
    "checked_forged": {"advert_check": {"on": True, "state": "on", "ignored": 3}},
    "off": {"advert_check": {"on": False, "state": "off"}},
    "unavailable": {"advert_check": {"on": False, "state": "unavailable"}},
    "missing": {},
    "empty": {"advert_check": {}},
    "odd": {"advert_check": {"on": False, "state": "something new"}}}) + ";\nconst out={};for(const k in cases) out[k]=f(cases[k]);console.log(JSON.stringify(out))"
r = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=60)
if r.returncode != 0:
    print("FAIL node could not run the page's expression:", r.stderr[:200]); sys.exit(1)
o = json.loads(r.stdout)
check(o["checked"].startswith("Signatures checked") and "forged" in o["checked_forged"], "checked says so: %s" % o["checked"])
for k in ("off", "unavailable", "missing", "empty", "odd"):
    check("Signatures checked" not in o[k] and "taken as sent" in o[k], f"{k}: never claims signatures are checked, and says adverts are taken as sent: {o[k]}")
check("switched off" in o["off"] and "can't be checked" in o["unavailable"], "off and unavailable are told apart")
print(f"{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
