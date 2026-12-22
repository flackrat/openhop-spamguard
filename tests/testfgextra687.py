# 6.87.0: extra hops for channel messages while FloodGuard's busy limit is on. Checked against openHop's own rule
# engine: off means exactly the old single rule; on lengthens the limit for channel messages only and never removes it;
# bad values fall back to off; the setting can change while running; counts do not double. Made-up values only.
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
def verdict(m, hops, ptype=5, route=1, ctx=None):
    c = {"route_type": route, "payload_type": ptype, "hop_count": hops, "local_transmission": False}
    if ctx is not None: c = ctx
    return PolicyEngine(m.policy["policy_engine"]).evaluate(P(hops), c).action
def sync(g): g.last_sync = 0; g.sync_pending = True; g.poll_once()
def setup(**kw):
    kw.setdefault("flood_spare_messages", False)
    m = mock(); g = guard(m, known_min_msgs=3, **kw); g.refresh_openhop_info = lambda *a, **k: None
    g.fg_can_act = lambda: True; g.fg["limit"] = 10
    return m, g
LIM = 10
# --- off: exactly the old single rule
m, g = setup(); sync(g)
fl = [r for r in m.policy["policy_engine"]["rules"] if "flood-limit" in r["name"]]
check(len(fl) == 1 and fl[0]["name"].endswith("(floodguard, 10+ hops)") and "payload_type" not in str(fl[0]["if"]), "T1 at 0 extra hops there is one rule, the same as before")
check(verdict(m, 10) == "drop" and verdict(m, 9) == "allow" and verdict(m, 10, ptype=2) == "drop", "T2 and every type stops at the plain limit")
# --- on: channel messages get the extra, everything else keeps the limit
m, g = setup(); g.apply_settings({"flood_message_extra_hops": 4}); sync(g)
fl = [r for r in m.policy["policy_engine"]["rules"] if "flood-limit" in r["name"]]
check(len(fl) == 2, "T3 two rules, not more")
check(verdict(m, 9) == "allow" and verdict(m, 10) == "allow" and verdict(m, 13) == "allow" and verdict(m, 14) == "drop", "T4 a channel message stops at the limit plus the extra, not before (boundary 13 and 14)")
check(all(verdict(m, h, ptype=t) == "drop" for t in (2, 4, 1, 8) for h in (10, 11, 14, 30)), "T5 other packet types still stop at the plain limit")
check(verdict(m, 9, ptype=2) == "allow", "T6 and still pass below it")
check(verdict(m, 30, ctx={"route_type": 1, "hop_count": 30, "local_transmission": False}) == "drop", "T7 a packet with no type is never let through past the longer limit")
check(verdict(m, 12, ctx={"route_type": 1, "hop_count": 12, "local_transmission": False}) in ("allow", "drop"), "T7a no type, inside the extra: handled without an error")
check(verdict(m, 30, route=2) == "allow" and verdict(m, 30, route=3) == "allow", "T8 direct packets are never touched")
# order: after your own rules and known-people, so spam blocks and known people are decided first
names = [r["name"] for r in m.policy["policy_engine"]["rules"]]
fi = [i for i, n in enumerate(names) if "flood-limit" in n]; ki = [i for i, n in enumerate(names) if "known-people" in n]
check(fi and ki and ki[0] < min(fi) and names.index("my own rule") < min(fi), "T9 both rules sit after your own rules and the known-people rule")
check(not any(r["then"]["action"] != "drop" for r in fl) and all("allow" not in str(r["then"]) for r in fl), "T10 neither rule is an allow rule")
# --- runtime changes: no stale or doubled rules
for ex, n_rules in ((0, 1), (6, 2), (2, 2), (0, 1)):
    g.apply_settings({"flood_message_extra_hops": ex}); sync(g)
    fl = [r for r in m.policy["policy_engine"]["rules"] if "flood-limit" in r["name"]]
    ids = [r["id"] for r in m.policy["policy_engine"]["rules"]]
    check(len(fl) == n_rules and len(ids) == len(set(ids)), f"T11 extra {ex}: {n_rules} rule(s), ids unique")
    check(verdict(m, 10 + ex) == "drop" and (ex == 0 or verdict(m, 10 + ex - 1) == "allow"), f"T12 extra {ex}: boundary at {10 + ex}")
# --- bad values
for bad, want in ((-3, 0), (99, 16), ("abc", 0), (None, 0), (True, 1), (2.9, 2), ([], 0)):
    g.cfg["flood_message_extra_hops"] = bad
    check(g.fg_msg_extra() == want, f"T13 value {bad!r} reads as {want}")
try:
    g.apply_settings({"flood_message_extra_hops": 99}); check(g.fg_msg_extra() <= 16, "T14 a value over 16 is refused or capped")
except ValueError: check(True, "T14 a value over 16 is refused or capped")
g.cfg["flood_message_extra_hops"] = 0
# --- off by default
check(sg.DEFAULT_CONFIG["flood_message_extra_hops"] == 0, "T15 off by default")
# --- counting: stopped and passed-only-because-of-extra, each message once, per hour
m, g = setup(); g.apply_settings({"flood_message_extra_hops": 4}); sync(g)
now = time.time()
_n = [0]
def pk(hops, sent, rid=None, drop=None):
    _n[0] += 1
    p = {"id": os.urandom(6).hex(), "timestamp": now + _n[0] * 0.01, "type": 5, "route": 1, "length": 60, "rssi": -100, "snr": 2.0, "transmitted": sent,
         "is_duplicate": False, "packet_hash": os.urandom(8).hex(), "original_path": json.dumps([os.urandom(1).hex().upper() for _ in range(hops)]), "payload": ""}
    if drop: p["drop_reason"] = drop; p["transmitted"] = False
    return p
for i in range(3): g.fg_observe(pk(12, True))          # passed only because of the extra
tab = g.fg_message_table(now + 1)
check(tab["passed"] == 3, f"T16 messages that passed only because of the extra are counted ({tab['passed']})")
before = tab["passed"]
tab2 = g.fg_message_table(now + 2)
check(tab2["passed"] == before and tab2["stopped"] == tab["stopped"], "T17 reading the table twice does not count twice")
rows = [r["saves"] for r in tab["rows"]]
check(rows == sorted(rows), "T18 a bigger extra never saves fewer")
g.apply_settings({"flood_message_extra_hops": 0}); g.fg_observe(pk(12, True))
check(g.fg_message_table(now + 3)["passed"] == before, "T19 with the extra off nothing is counted as passed because of it")
# stopped: counted once each, in the right bucket, by hops past the base limit
rid = g.rule_ids.get("flood:limit-msg")
g.apply_settings({"flood_message_extra_hops": 4}); sync(g); rid = g.rule_ids.get("flood:limit-msg")
s0 = g.fg_message_table(now + 4)["stopped"]
for hh in (14, 14, 17, 40): g.fg_observe(pk(hh, False, drop=f"Policy blocked packet (rule {rid})"))
t = g.fg_message_table(now + 5)
check(t["stopped"] - s0 == 4, f"T20 four stopped messages count four ({t['stopped'] - s0})")
g.fg_observe(pk(14, False, drop=f"Policy blocked packet (rule {rid})"))
check(g.fg_message_table(now + 6)["stopped"] - s0 == 5, "T21 each new stop adds one")
# --- missing or unknown types fail to the plain limit, in the rules and in the counting, at several extras
for ex in (1, 4, 16):
    m, g = setup(); g.apply_settings({"flood_message_extra_hops": ex}); sync(g)
    for label, mk in (("no type", lambda h: {"route_type": 1, "hop_count": h, "local_transmission": False}),
                      ("type None", lambda h: {"route_type": 1, "payload_type": None, "hop_count": h, "local_transmission": False}),
                      ("type 99", lambda h: {"route_type": 1, "payload_type": 99, "hop_count": h, "local_transmission": False})):
        got = [PolicyEngine(m.policy["policy_engine"]).evaluate(P(h), mk(h)).action for h in (9, 10, 10 + ex, 10 + ex + 1)]
        check(got == ["allow", "drop", "drop", "drop"], f"T22 extra {ex}, {label}: stops at the plain limit, never later ({got})")
    check(g.fg_over(10, -1, 1) and g.fg_over(10, 99, 1) and not g.fg_over(9, -1, 1), f"T23 extra {ex}: the hourly record attributes missing and unknown types to the plain limit, as the rules do")
    check(not g.fg_over(10, 5, 1) and g.fg_over(10 + ex, 5, 1), f"T24 extra {ex}: and channel messages to the longer one")
print("testfgextra687: %d ok, %d failed" % (ok, fail)); sys.exit(1 if fail else 0)
