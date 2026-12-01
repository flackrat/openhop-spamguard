# Every endpoint, one by one: with a page password set, a request without it changes nothing and reads nothing.
# The list of endpoints is read from spamguard.py itself, so a new one is covered the day it is added.
import json, re, threading, http.client, logging, os
from harness import *
logging.disable(logging.WARNING)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)

src=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","spamguard.py"),encoding="utf-8").read()
post_part=src[src.index("        def do_POST(self):"):]
post_part=post_part[:post_part.index("\n    return Handler") if "\n    return Handler" in post_part else len(post_part)]
posts=set(re.findall(r'if path == "([a-z_/]+)"',post_part))
for grp in re.findall(r'if path in \(([^)]*)\)',post_part):
    posts|=set(re.findall(r'"([a-z_/]+)"',grp))
posts|=set(sg.ACTIONS)   # the actions the page sends, handled by name
check(len(posts)>=40,"found the endpoints that make changes: %d"%len(posts))

m=mock(); g=guard(m, floodguard=False); g.cfg["listen_api_key"]="quarry-test-key"
before=json.dumps(g.cfg,sort_keys=True,default=str)
srv=sg.QuietServer(("127.0.0.1",0),sg.make_handler(g)); port=srv.server_address[1]
threading.Thread(target=srv.serve_forever,daemon=True).start()
def req(method,path,body=None,headers=None):
    c=http.client.HTTPConnection("127.0.0.1",port,timeout=10)
    c.request(method,path,body=body,headers=headers or {})
    r=c.getresponse(); d=r.read(); c.close(); return r.status,d
H={"Content-Type":"application/json","Host":"localhost"}
for p in sorted(posts):
    st,_=req("POST","/"+p.strip("/"),json.dumps({"level":90,"version":"99.0.0","sender":"Quarry Ann"}),H)
    check(st==401,"POST /%s without the password is refused: %s"%(p,st))
    st,_=req("POST","/"+p.strip("/"),json.dumps({}),dict(H,**{"X-API-Key":"wrong"}))
    check(st==401,"POST /%s with a wrong password is refused: %s"%(p,st))
check(json.dumps(g.cfg,sort_keys=True,default=str)==before,"and nothing changed")
for p in ("/status","/rules","/diagnostics","/evidence?days=1"):
    st,d=req("GET",p,headers={"Host":"localhost"})
    check(st==401 and b"Quarry" not in d,"GET %s without the password reads nothing: %s"%(p,st))
st,_=req("GET","/status",headers={"Host":"localhost","X-API-Key":"quarry-test-key"})
check(st==200,"with the password the page data comes back")
st,d=req("GET","/health",headers={"Host":"localhost"})
check(st in (200,503) and set(json.loads(d))<={"state","problems","warnings","uptime","last_check","checks","openhop_ok",
      "rules_expected","rules_seen","restarts","watchdog","version"},"the open health check says only how it is")
srv.shutdown()
print(f"{ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
