# Experimental: a sudden burst on a new channel SpamGuard can't read is held only on the repeater it comes in through.
# All codes are made up.
import sys, logging
from harness import *
logging.disable(logging.WARNING)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)

def burst(g, tag, n, hop="BA", age_days=0):
    now=time.time()
    for i in range(n):
        g._chan_note(bytes([tag])+os.urandom(40), None, now-300+i, {"original_path":json.dumps([hop,"AA"])})
    if age_days:
        g.chan_heard[f"h:{tag:02x}"]["first"]=now-age_days*86400

def ev(m, tag, path, ptype=5):
    class P:
        def __init__(s): s.payload=bytearray([tag])+bytearray(20); s.transport_codes=[0,0]; s.decrypted=None
        def get_path_hashes_hex(s): return path
        def get_payload_type(s): return ptype
        def get_payload(s): return s.payload
    return PolicyEngine(m.policy["policy_engine"]).evaluate(P(),{"payload_type":ptype,"route_type":1,"hop_count":len(path)}).action

check(sg.DEFAULT_CONFIG["private_burst_hold"] is False, "off by default")
m=mock(); g=guard(m, private_burst_hold=True); g.apply_settings({"mode":"protect"})
burst(g, 0x5A, 40)
check(len(g.private_bursts(time.time()))==1, "a new private channel bursting through one repeater is seen")
g.poll_once(); g.last_sync=0; g.sync_pending=True; g.poll_once()
held=[b for b in g.blocks.values() if b.get("source")=="chan-auto"]
check(len(held)==1 and held[0]["value"]["chan"]==0x5A, "it is held by itself when the setting is on")
check(ev(m,0x5A,["BA","AA"])!="allow", "that channel from that repeater is stopped")
check(ev(m,0x5B,["BA","AA"])=="allow", "another channel from the same repeater is untouched")
check(ev(m,0x5A,["CC","AA"])=="allow", "the same channel from another repeater is untouched")
# a channel with history is never held
m2=mock(); g2=guard(m2, private_burst_hold=True); g2.apply_settings({"mode":"protect"})
burst(g2, 0x6B, 40, age_days=10)
check(not g2.private_bursts(time.time()), "a channel heard here for days is never held")
# spread over many repeaters: not held
m3=mock(); g3=guard(m3, private_burst_hold=True)
for h in ("B1","B2","B3","B4"): burst(g3, 0x7C, 10, hop=h)
check(not g3.private_bursts(time.time()), "a busy channel arriving through many repeaters is not held")
# small amounts: not held
m4=mock(); g4=guard(m4, private_burst_hold=True); burst(g4, 0x7D, 10)
check(not g4.private_bursts(time.time()), "a few messages are not a burst")
# off: nothing held
m5=mock(); g5=guard(m5); g5.apply_settings({"mode":"protect"}); burst(g5, 0x5A, 40)
g5.poll_once()
check(not any(b.get("source")=="chan-auto" for b in g5.blocks.values()), "nothing is held with the setting off")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
