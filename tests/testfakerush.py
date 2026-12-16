# A rush of repeaters never heard before that share a spot, have machine-made names, or arrive far too fast is flagged
# (a warning only). All values are made up.
import os, sys, json, time, struct, logging
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import *
logging.disable(logging.WARNING)
ok=bad=0
def check(c,m):
    global ok,bad
    if c: ok+=1
    else: bad+=1; print("FAIL:",m)
def advert(name,lat=40.1,lon=-96.2,pub=None):
    pub=pub or os.urandom(32)
    ts=struct.pack("<I",int(time.time()))
    app=bytes([0x92])+struct.pack("<ii",int(lat*1e6),int(lon*1e6))+name.encode()+b"\0"
    return (pub+ts+os.urandom(64)+app).hex()
def fresh(**o):
    g=guard(mock(),**o); g._started=time.time()-7*3600; return g
def send(g,payload,hop="AB"):
    g.learn_advert({"payload":payload,"original_path":json.dumps([hop,"CD"]),"timestamp":time.time(),"packet_hash":os.urandom(6).hex()})

check(sg.DEFAULT_CONFIG["advert_watch"] is True,"on by default; it only warns")
# machine-made names sharing one spot
g=fresh()
for i in range(8): send(g,advert(os.urandom(5).hex().upper(),40.1,-96.2))
check(g.advert_alert and g.advert_alert["count"]>=6,"a rush of machine-named repeaters at one spot is flagged")
check(g.stats.get("advert_alerts")==1,"it is raised once, not for every new repeater")
# many fast arrivals with ordinary names and different spots
g=fresh()
for i in range(13): send(g,advert(f"Quarry Rpt {i}",40.0+i*0.05,-96.0-i*0.03))
check(g.advert_alert is not None,"far more new repeaters than usual is flagged")
# a few real ones, ordinary names, different spots: nothing
g=fresh()
for i in range(7): send(g,advert(f"Quarry Rpt {i}",40.0+i*0.05,-96.0-i*0.03))
check(g.advert_alert is None,"a handful of ordinary new repeaters is not flagged")
# just after a start, everything looks new: not counted
g=guard(mock())
for i in range(20): send(g,advert(os.urandom(5).hex().upper()))
check(g.advert_alert is None,"keys heard just after a start are not counted as new")
# the same repeaters again are not new
g=fresh(); keys=[os.urandom(32) for _ in range(8)]
for k in keys: send(g,advert("Quarry Rpt",pub=k))
n=len(g.advert_new)
for k in keys: send(g,advert("Quarry Rpt",pub=k))
check(len(g.advert_new)==n,"repeaters already heard are not counted again")
# off
g=fresh(advert_watch=False)
for i in range(8): send(g,advert(os.urandom(5).hex().upper()))
check(g.advert_alert is None,"nothing is flagged with the setting off")
print(f"{ok} passed, {bad} failed"); sys.exit(1 if bad else 0)
