# openHop has to be able to read every channel SpamGuard protects, or a hold that covers all channels does nothing there. It
# rebuilds its own channel groups at every save, so the keys go in its list of channels, which it keeps. The mock does what
# the real one does. All names, channels and messages are made up.
import sys, logging
from harness import *
logging.disable(logging.CRITICAL)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
K=sg.hashtag_secret; PUB=sg.PUBLIC_CHANNEL_KEY; CH={"Public":PUB,"#quarrytalk":K("#quarrytalk"),"#depot":K("#depot")}
def go(g): g.last_sync=0; g.sync_pending=True; g.poll_once()
def make(objs=None, groups=None, **kw):
    m=mock()
    if groups: m.policy["groups"]=groups
    if objs is not None: m.policy["policy_engine"]["objects"]=objs
    g=guard(m, **{"hashtag_channels":["#quarrytalk","#depot"], **kw}); g.apply_settings({"mode":"protect"}); go(g); return m,g
def ask(m, who="Quarry Bob", txt="morning all, how is everyone", path=("C4","B7"), chans=CH):
    return {c:m.decide(who,txt,list(path),k) for c,k in chans.items()}
ALL=lambda a: dict.fromkeys(CH,a)
chans=lambda m: m.policy["policy_engine"]["objects"].get("channels")

# holds that name no channel work on every channel SpamGuard protects, with no other rule to carry the keys
m,g=make(); T0=time.time(); g.known["Quarry Ann"]=[T0-9*86400,T0,50]
g._add_block("hop:C4","hop","C4","x","manual",ttl=9999); go(g)
check(ask(m)==ALL("drop"), f"a repeater hold works on every channel ({ask(m)})")
check(ask(m,"Quarry Ann")==ALL("allow"), f"and people SpamGuard knows get through it on every channel ({ask(m,'Quarry Ann')})")
check(ask(m,chans={"other":K("#elsewhere")})=={"other":"allow"}, "a channel it doesn't read is left alone")
g.blocks.clear(); g._add_block("lockdown","lockdown",None,"x","manual",ttl=9999); go(g)
check(ask(m)==ALL("drop") and ask(m,"Quarry Ann")==ALL("allow"), f"a lockdown too ({ask(m)})")
g.blocks.clear(); go(g); check(ask(m)==ALL("allow"), "and nothing is held once they end")

# nothing is written again when nothing changed
n=m.posts
for _ in range(4): g.sync_policy()
check(m.posts==n, f"openHop's rules aren't written again when they are as they should be ({m.posts-n})")

# messages it can read are never taken for unreadable ones in a flood
g.apply_settings({"floodguard":True}); g._fg_guard_on=lambda k: k=="unread"; g.fg.update(acting=True,limit=18,since=T0-600); g.fg_can_act=lambda: True; go(g)
far=[f"{i:02X}" for i in range(16,38)]; names=[r["name"] for r in m.policy["policy_engine"]["rules"]]
check(any("flood-limit-unreadable" in n for n in names), "the limit for unreadable messages is on")
class P:   # a flooded channel message, as openHop sees it
    def __init__(s,key): s.payload=bytearray(bytes.fromhex(enc("Quarry Cy","anyone about tonight",key))); s.transport_codes=[0,0]
    def get_path_hashes_hex(s): return far
    def get_payload_type(s): return 5
    def get_payload(s): return s.payload
flood=lambda key: PolicyEngine(m.policy["policy_engine"]).evaluate(P(key),{"payload_type":5,"hop_count":len(far),"route_type":1}).action
check([flood(k) for k in CH.values()]==["allow"]*3, f"far-off messages on channels it reads pass ({[flood(k) for k in CH.values()]})")
check(flood(K("#elsewhere"))=="drop", "far-off ones nobody here can read are what it stops")

# your own channels in openHop's list are kept as they are, and SpamGuard's aren't offered back to you
mine=K("#mine")
for yours in ({"mine":mine}, [{"name":"mine","secret":mine}], {"mine":{"secret":mine,"note":"x"}}):
    m,g=make({"channels":yours}); now=chans(m); left,keys=sg._split_channels(now)
    check(left==yours and keys==sorted(CH.values()), f"yours are kept beside SpamGuard's ({type(yours).__name__})")
    check(set(g.openhop_channels)=={"mine"}, f"only yours are offered on the page ({set(g.openhop_channels)})")
    check(mine in g._owner_keys and not set(CH.values()) & g._owner_keys, "and SpamGuard's keys never count as yours")
    n=m.posts; g.sync_policy(); check(m.posts==n, "nothing is written again")
    sg.remove_rules(dict(g.file_cfg)); check(chans(m)==yours, f"uninstalling takes only SpamGuard's away ({chans(m)})")
m,g=make({"channels":"odd"}); check(chans(m)=="odd", "a list openHop couldn't read either is left alone")
m,g=make(); sg.remove_rules(dict(g.file_cfg)); check("channels" not in m.policy["policy_engine"]["objects"], "uninstalling leaves no empty list behind")
# your own groups in openHop stay, and keys an earlier SpamGuard left there go
grp={"channel_hashes":[{"id":"ours","entries":[{"value":"0x5A"}]}]}
m,g=make(groups=grp); check(m.policy["policy_engine"]["objects"]["channel_hash_groups"]=={"ours":["0x5A"]}, "your own groups stay")
m.policy["policy_engine"]["objects"]["channel_hash_groups"]={"ours":["0x5A"],"spamguard":["aa"]}; n=m.posts; g.sync_policy()
check(m.posts==n+1 and "spamguard" not in m.policy["policy_engine"]["objects"]["channel_hash_groups"], "what an earlier version left there is cleared")

# a channel taken off SpamGuard's list goes from openHop's as well, and one added is there
m,g=make(); g.cfg["channels"].pop("#depot"); go(g)
check(sg._split_channels(chans(m))[1]==sorted([PUB,K("#quarrytalk")]), "a channel no longer read is taken off")
g.cfg["channels"]["#newquarry"]=K("#newquarry"); go(g); check(K("#newquarry") in sg._split_channels(chans(m))[1], "a new one is added")
check(not g.last_error, f"no errors ({g.last_error})")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
