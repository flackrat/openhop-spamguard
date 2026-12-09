# 6.67.0: a repeater advert only teaches the map where it is, or which way it came in, if its signature is genuine.
import os, sys, json, time, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import *
from Crypto.PublicKey import ECC
from Crypto.Signature import eddsa
ok=bad=0
def check(c,m):
    global ok,bad
    if c: ok+=1
    else: bad+=1; print("FAIL:",m)
def advert(priv,pub,name,sign=True,lat=40.1,lon=-96.2):
    ts=struct.pack("<I",int(time.time()))
    app=bytes([0x92])+struct.pack("<ii",int(lat*1e6),int(lon*1e6))+name.encode()+b"\0"
    sig=eddsa.new(priv,"rfc8032").sign(pub+ts+app) if sign else os.urandom(64)
    return (pub+ts+sig+app).hex()
def pk():
    k=ECC.generate(curve="Ed25519"); return k,k.public_key().export_key(format="raw")
m=mock(); g=guard(m,verify_adverts=True)
priv,pub=pk()
def send(payload,path):
    g.learn_advert({"payload":payload,"original_path":json.dumps(path),"timestamp":time.time(),"packet_hash":os.urandom(6).hex()})
send(advert(priv,pub,"Hill Rpt",True),["AB","CD"])
check(len(g.adv_routes)==1,"a correctly signed repeater advert is learnt")
n=len(g.adv_routes)
for i in range(5): send(advert(priv,pub,"Hill Rpt",False),[f"{i:02X}","CD"])
check(len(g.adv_routes)==n,"made-up adverts claiming the same key with a bad signature teach nothing")
check(g.stats.get("forged_adverts",0)==5,"and they are counted")
# the harness default (and replay) keeps accepting unsigned rebuilt adverts
g2=guard(mock())
g2.learn_advert({"payload":advert(priv,pub,"Hill Rpt",False),"original_path":json.dumps(["AB"]),"timestamp":time.time(),"packet_hash":"x1"})
check(len(g2.adv_routes)==1,"with the check off (replay, test harness) rebuilt adverts still count")
print(f"{ok} passed, {bad} failed"); sys.exit(1 if bad else 0)
