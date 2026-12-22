# 6.92.0: FloodGuard's busy limit leaves channel messages alone by default; every other kind of flood packet, and a
# packet of missing or unknown type, still stops at the limit. Checked against openHop's own rule engine. Made-up values.
import sys, logging
from harness import *
logging.disable(logging.WARNING)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
class P:
    def __init__(s, hops=0):
        s.path = [os.urandom(1).hex().upper() for _ in range(hops)]; s.payload = bytearray(os.urandom(40)); s.transport_codes = [0, 0]
    def get_path_hashes_hex(s): return s.path
    def get_payload_type(s): return 5
    def get_payload(s): return s.payload
def verdict(m, hops, ptype=5, ctx=None):
    c = ctx or {"route_type": 1, "payload_type": ptype, "hop_count": hops, "local_transmission": False}
    return PolicyEngine(m.policy["policy_engine"]).evaluate(P(hops), c).action
def setup(**kw):
    m = mock(); g = guard(m, known_min_msgs=3, **kw); g.refresh_openhop_info = lambda *a, **k: None
    g.fg_can_act = lambda: True; g.fg["limit"] = 10; g.last_sync = 0; g.sync_pending = True; g.poll_once()
    return m, g
check(sg.DEFAULT_CONFIG["flood_spare_messages"] is True, "S1 on by default")
m, g = setup()
check(all(verdict(m, h) == "allow" for h in (9, 10, 20, 30)), "S2 channel messages are never held by the busy limit")
check(all(verdict(m, h, ptype=t) == "drop" for t in (1, 2, 4, 8) for h in (10, 20)) and verdict(m, 9, ptype=2) == "allow", "S3 other kinds still stop at the limit")
check(verdict(m, 20, ctx={"route_type": 1, "hop_count": 20, "local_transmission": False}) == "drop", "S4 a packet with no type still stops at the limit")
check(not g.fg_over(20, 5, 1) and g.fg_over(20, 2, 1), "S5 counts agree with the rules")
check(len([r for r in m.policy["policy_engine"]["rules"] if "flood-limit" in r["name"]]) == 1, "S6 one rule")
m, g = setup(flood_spare_messages=False)
check(verdict(m, 10) == "drop" and verdict(m, 9) == "allow", "S7 off: the old behaviour, messages stop at the limit")
m, g = setup(flood_spare_messages=False, flood_message_extra_hops=4)
check(verdict(m, 13) == "allow" and verdict(m, 14) == "drop", "S8 off with extra hops: as before")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
