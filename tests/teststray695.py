# What some radios and apps leave after the end of a message (a signature, old bytes) isn't seen by anybody, but openHop's
# rules read it: an ordinary message must not be held for it. And the page counts everyone SpamGuard knows, also while a hold
# on new names makes the newest of them wait. All names and messages are made up.
import sys, logging
from harness import *
logging.disable(logging.CRITICAL)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
def go(g): g.last_sync=0; g.sync_pending=True; g.poll_once()
m=mock(); g=guard(m,symbol_junk=True); g.apply_settings({"mode":"protect"}); go(g)
class P:   # a channel message as openHop hears it
    def __init__(s,raw): s.payload=bytearray(bytes.fromhex(enc("","",raw=raw))); s.transport_codes=[0,0]
    def get_path_hashes_hex(s): return ["B7","C4","9E"]
    def get_payload_type(s): return 5
    def get_payload(s): return s.payload
def both(raw):   # what openHop does with it, and what SpamGuard's own records say
    act=PolicyEngine(m.policy["policy_engine"]).evaluate(P(raw),{"payload_type":5,"hop_count":3,"route_type":1}).action
    r=sg.decrypt_group_text(bytes(P(raw).payload),g.cfg["channels"]); e=sg.Event(time.time(),["B7","C4","9E"],r["sender"] or "?",r["text"],"Public")
    return act, "drop" if any(g.block_matches(b,e) for b in g.blocks.values() if b.get("source")=="junk") else "allow"
HI=b"quarryHill: Hello from the quarry"; SIG=sg.SIGNED_MARK+bytes(range(130,202))
for nm,raw in {"nothing after it":HI,"stray bytes after the end":HI+b"\x00\x9c\xf3\x02\x41\x88","a signature after the end":HI+SIG,"half an emoji at the end":HI+b" \xf0\x9f"}.items():
    check(both(raw)==("allow","allow"), f"a newcomer's greeting goes out: {nm} ({both(raw)})")
junk=bytes([0x9c,0x28,0xf3,0x02,0x9d,0x41,0x88,0xe1,0x20,0xb0,0x7a,0xff]*3)
check(both(junk)==("drop","drop"), f"raw bytes with no name are still held ({both(junk)})")
check(both(b"quarryXX: "+junk)==("drop","drop"), f"and raw bytes under a name ({both(b'quarryXX: '+junk)})")
check(both(b"quarryXX: win {now} \\ here")==("drop","drop"), "the other junk symbols are held as before")

# known people
m=mock(); g=guard(m,flood_recent_known=True,known_min_msgs=3,known_min_minutes=5); g.apply_settings({"mode":"protect"}); T=time.time()
for i in range(8): g.known[f"Quarry Old {i}"]=[T-20*86400,T-60,40]
for i in range(5): g.known[f"Quarry New {i}"]=[T-900,T-60,4]
go(g); k=g.status()["known"]; check((k["count"],k["waiting"])==(13,0) and len(g.known_list())==13, f"everyone it knows, none waiting ({k['count']}, {k['waiting']})")
g._add_block("newnames:Public","newnames",None,"x","newname-flood",ttl=900,extra={"only_channel":"Public"}); go(g); k=g.status()["known"]; d=g.diagnostics()["counts"]
check((k["count"],k["waiting"])==(13,5), f"still everyone while new names are held, and how many wait with them ({k['count']}, {k['waiting']})")
check((d["known_people"],d["known_waiting"])==(13,5), "the diagnostics say the same")
check(len(g.known_list())==8 and "Quarry New 1" not in m.policy["policy_engine"]["objects"]["spamguard"]["known_senders"], "openHop still gets only those who aren't new")
check(not g.last_error, f"no errors ({g.last_error})")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
