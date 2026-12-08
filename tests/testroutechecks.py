# 6.66.0: route checks are retired. Nothing is ever transmitted, whatever an older version saved in the config
# file or the page settings, and the page can't switch them back on. The plan is still worked out for the map.
# Was (6.55.0): route checks (experimental, off by default, transmits). A trace follows the spam's own route out to one
# exact repeater, named by 4 bytes of its key, and back; only at night, only with the radio quiet, under an hourly
# limit, once a week per pair; nothing is sent until openHop offers route traces. Made-up keys and names only.
import sys, os, time, logging
from harness import *
logging.disable(logging.WARNING)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
lt=time.localtime(); night=time.mktime((lt.tm_year,lt.tm_mon,lt.tm_mday,3,0,0,0,0,-1)); day=night+9*3600
m=mock(); g=guard(m); g.poll_once()
K1="B6AA00110000000000000000000000000000000000000000000000000000AA01"; K2="B6BB00220000000000000000000000000000000000000000000000000000BB02"
N04="04CC00330000000000000000000000000000000000000000000000000000CC03"; NE="EECC00440000000000000000000000000000000000000000000000000000CC04"
g.adv_routes[K1+"|63"]=[5,time.time(),40.0,-95.0,"Quarry North"]; g.adv_routes[K2+"|27"]=[5,time.time(),40.5,-96.0,"Quarry South"]; g._adv_stamp+=1
learned={("04","EE"):{"key":N04,"name":"Quarry Four","lat":40.1,"lon":-95.1},("EE","ME"):{"key":NE,"name":"Quarry Edge","lat":40.2,"lon":-95.2}}
g._learned=lambda: learned
g._geo={"ts":time.time(),"ent":{"entries":[{"kind":"area","code":"B6","code_check":{"verdict":"made_up"},"routes":[{"path":"B6>04>EE","n":30}]}]}}
plan=g.route_check_plan()
check(len(plan)==2 and {p["key"][:8] for p in plan}=={"B6AA0011","B6BB0022"},"each repeater using the code is checked against where the spam entered: %s"%[p["pair"] for p in plan])
check(plan[0]["path"]==["EECC0044","04CC0033",plan[0]["key"][:8],"04CC0033","EECC0044"],"the trace goes out along the spam's route, to one exact repeater, and back: %s"%plan[0]["path"])
calls=[]; real_api=g._api
def spy(method, path, *a, **k):
    calls.append(path); return real_api(method, path, *a, **k)
g._api=spy
g.fg["busy_now"]=3.0
check(g.route_check_step(night) is None and "/api/trace" not in calls,"nothing is sent at night with the radio quiet")
r=g.apply_settings({"route_checks":True,"route_checks_per_hour":6})
check("route_checks" not in g.settings and "route_checks" not in g.cfg,"the page (or an old script) can't switch them on, and it isn't an error")
check(g.route_check_step(night+60) is None and "/api/trace" not in calls,"still nothing sent after trying to switch them on")
check(not any(m2["key"].startswith("route_checks") for m2 in sg.SETTINGS_META),"the settings are gone from the page")
check(g.status()["route_checks"]["on"] is False,"the page shows them as off")
# An upgrade from an install that had them on, in the config file and in the saved page settings
import tempfile, json as _j
d=tempfile.mkdtemp(); cp=os.path.join(d,"c.json")
_j.dump({"route_checks":True,"route_checks_per_hour":"6"},open(cp,"w"))
lc=sg.load_config(cp); check("route_checks" not in lc and "route_checks_per_hour" not in lc,"a config file that switched them on is ignored")
fc=dict(g.file_cfg); fc["route_checks"]=True
g.settings["route_checks"]=True; g.settings["route_checks_per_hour"]=6   # as an older version would have saved it
g._save_state(force=True)
check(sg.read_state_file(g.cfg["state_file"]+".gz").get("settings",{}).get("route_checks") is True,"(the saved state really does say on)")
g2=sg.SpamGuard(fc); calls2=[]
g2._api=lambda method,path,*a,**k: calls2.append(path) or {}
g2.fg["busy_now"]=3.0
check("route_checks" not in g2.cfg and "route_checks" not in g2.settings,"saved settings from an older version that had them on are dropped")
check(g2.route_check_step(night) is None and "/api/trace" not in calls2,"and the upgraded install sends nothing")
check(not any("route_check" in getattr(t,"__name__","") for t in getattr(g2,"_tasks",[]) or []),"route checks aren't in the background tasks")
print(f"{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
