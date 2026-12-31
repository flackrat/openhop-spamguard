# 6.92.0: FloodGuard leaves people's messages (channel, direct, receipts) alone by default; every other kind of flood packet, and a
# packet of missing or unknown type, still stops at the limit. Checked against openHop's own rule engine. Made-up values.
import sys, logging, time
from harness import *
logging.disable(logging.WARNING)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
class P:
    def __init__(s, hops=0):
        s.path = [os.urandom(1).hex().upper() for _ in range(hops)]; s.payload = bytearray(os.urandom(40)); s.transport_codes = [0x4A2B, 0]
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
check(all(verdict(m, h, ptype=t) == "allow" for t in (2, 3, 8, 5) for h in (10, 32, 40)), "S2b nor are direct messages and their receipts, or any of them by the no-region limit")
check(all(verdict(m, h, ptype=t) == "drop" for t in (0, 1, 4, 6, 7, 9) for h in (10, 20)) and verdict(m, 9, ptype=6) == "allow", "S3 other kinds still stop at the limit")
check(verdict(m, 20, ctx={"route_type": 1, "hop_count": 20, "local_transmission": False}) == "drop", "S4 a packet with no type still stops at the limit")
check(not g.fg_over(40, 5, 1) and not g.fg_over(40, 2, 1) and g.fg_over(20, 6, 1), "S5 counts agree with the rules")
check(len([r for r in m.policy["policy_engine"]["rules"] if "flood-limit" in r["name"]]) == 1, "S6 one rule")
m, g = setup(flood_spare_messages=False)
check(verdict(m, 10) == "drop" and verdict(m, 9) == "allow", "S7 off: the old behaviour, messages stop at the limit")
m, g = setup(flood_spare_messages=False, flood_message_extra_hops=4)
check(verdict(m, 13) == "allow" and verdict(m, 14) == "drop", "S8 off with extra hops: as before")
check(verdict(m, 32) == "drop", "S9 off: the no-region limit covers messages again")
# --- backstop: kinds SpamGuard can't check are only spared while they aren't the flood
def air(g, kind, n, other=0):
    now = time.time(); g.air_kind.clear(); g._fg_direct_heavy = lambda *_: True   # a lot of them: how much is a lot is testfgdirect's job
    for i in range(n): g.air_kind.append((now - 100 + i, 500.0, kind))
    for i in range(other): g.air_kind.append((now - 100 + i, 500.0, ""))
    return now
m, g = setup(); now = air(g, "direct", 40, 20)
check(g._fg_backstop(now, True) and g.fg_spared() == (5,), "B1 a flood made of direct messages loses its exemption")
check(g.fg_over(20, 2, 1) and not g.fg_over(20, 5, 1), "B2 channel messages keep theirs")
check(not g._fg_backstop(now, True), "B3 said once, not every poll")
g.air_kind.clear(); g.fg["guard_direct"] = now - 1801
check(g._fg_backstop(now, True) and 2 in g.fg_spared(), "B4 and gets it back after half an hour of quiet")
m, g = setup(); now = air(g, "direct", 20, 60)
check(not g._fg_backstop(now, True) and 2 in g.fg_spared(), "B5 ordinary amounts change nothing")
m, g = setup(); now = air(g, "direct", 40)
check(not g._fg_backstop(now, False), "B6 nothing happens while the radio isn't flooded")
m, g = setup(); now = air(g, "unread", 40, 10); g._fg_backstop(now, True)
rs = [r for r in g._build_flood() if "unreadable" in r["name"]]
check(len(rs) == 3 and {"field": "channel_decryptable", "op": "equals", "value": False} in rs[0]["if"]["all"] and 5 in g.fg_spared(), "B7 a flood of unreadable channel packets is limited, readable channel messages are not")
m.policy["policy_engine"]["rules"] = g._build_flood()
check(verdict(m, 9) == "allow", "B8 near packets still pass")
def mixed(nd, nu, no):
    now = time.time(); g = setup()[1]; g.air_kind.clear(); g._fg_direct_heavy = lambda *_: True
    for k, n in (("direct", nd), ("unread", nu), ("", no)):
        for i in range(n): g.air_kind.append((now - 200 + i, 500.0, k))
    g._fg_backstop(now, True); return g.fg["guards"]
check(mixed(19, 0, 0) == [] and mixed(20, 0, 0) == ["direct"], "B9 boundary: 19 packets are too few, 20 are enough")
check(mixed(49, 0, 51) == [] and mixed(50, 0, 50) == ["direct"], "B10 boundary: 49% is spared, half is not")
check(mixed(40, 40, 20) == ["direct", "unread"], "B11 a flood split between the two kinds is caught")
check(mixed(26, 20, 54) == [], "B12 an ordinary busy mix is not")
check(mixed(60, 5, 35) == ["direct"], "B13 a small part of a mix keeps its exemption")
check(mixed(30, 0, 70) == [], "B14 direct messages in someone else's flood stay spared")
m, g = setup(); now = air(g, "direct", 40); g._fg_backstop(now, True); g.air_kind.clear()
on = [g._fg_guard_on("direct", now + d) for d in (1, 1799, 1801)]
check(on == [True, True, False], "B15 it ends by itself after half an hour, and quiet does not renew it")
# --- unreadable channel packets and the no-region limit (6.92.1), judged by openHop's engine
KNOWN = bytes.fromhex(enc("Quarry Ann", "ordinary words here"))
class Q(P):
    def __init__(s, hops, readable): super().__init__(hops); s.payload = bytearray(KNOWN if readable else bytes([KNOWN[0] ^ 0x5A]) + os.urandom(35))
def judge(m, hops, readable, route=1, ptype=5):
    return PolicyEngine(m.policy["policy_engine"]).evaluate(Q(hops, readable), {"route_type": route, "payload_type": ptype, "hop_count": hops, "local_transmission": False}).action
def unread_setup(limit, unscoped=20, guard_unread=True, guard_direct=False, mode="protect", **kw):
    m = mock(); g = guard(m, known_min_msgs=3, flood_max_unscoped=unscoped, channels={"Public": sg.PUBLIC_CHANNEL_KEY, "#quarrytalk": sg.hashtag_secret("#quarrytalk")}, **kw); g.refresh_openhop_info = lambda *a, **k: None
    g.settings["flood_max_unscoped"] = unscoped; g.fg_can_act = lambda: True; g.cfg["mode"] = mode; g.fg["limit"] = limit
    if guard_unread: g.fg["guard_unread"] = time.time()
    if guard_direct: g.fg["guard_direct"] = time.time()
    g.last_sync = 0; g.sync_pending = True; hold = (dict(g.fg), g.fg_decide); g.fg_decide = lambda *a, **k: False
    g.poll_once(); g.fg_decide = hold[1]   # the whole policy as openHop gets it, with the channel keys that say what is readable
    return m, g
for limit in (None, 30):
    m, g = unread_setup(limit)
    check([judge(m, h, False) for h in (19, 20, 21)] == ["allow", "drop", "drop"], f"U1 unreadable packets stop at the no-region limit (busy limit {limit})")
    check([judge(m, h, True) for h in (19, 20, 21, 40)] == ["allow"] * 4, f"U2 readable messages never do (busy limit {limit})")
    check(judge(m, 25, False, route=0) == "allow", "U3 a packet with a region is not touched by the no-region limit")
    check([g.fg_over(h, 5, 1, True) for h in (19, 20)] == [False, True] and not g.fg_over(40, 5, 1), "U4 the counts agree with the rules")
TAG = bytes.fromhex(enc("Quarry Ann", "ordinary words here", key=sg.hashtag_secret("#quarrytalk")))
m, g = unread_setup(10); q = Q(40, True); q.payload = bytearray(TAG)
check(PolicyEngine(m.policy["policy_engine"]).evaluate(q, {"route_type": 1, "payload_type": 5, "hop_count": 40, "local_transmission": False}).action == "allow", "U4b nor do messages on any other channel you read")
# several channels read at once, one with a private key, all judged by the same policy
CH = {"Public": sg.PUBLIC_CHANNEL_KEY, "#quarrytalk": sg.hashtag_secret("#quarrytalk"), "#quarrynews": sg.hashtag_secret("#quarrynews"), "Quarry crew": "5a" * 16}
m, g = unread_setup(10); g.cfg["channels"].update(CH); g.last_sync = 0; g.sync_pending = True; f_ = g.fg_decide; g.fg_decide = lambda *a, **k: False; g.poll_once(); g.fg_decide = f_
def onair(payload, hops=40):
    q = Q(hops, True); q.payload = bytearray(payload)
    return PolicyEngine(m.policy["policy_engine"]).evaluate(q, {"route_type": 1, "payload_type": 5, "hop_count": hops, "local_transmission": False}).action
got = {n: onair(bytes.fromhex(enc("Quarry Ann", "ordinary words here", key=k))) for n, k in CH.items()}
check(set(got.values()) == {"allow"}, f"U4c four channels together: every readable message passes ({got})")
bad = {n: onair(bytes([sg.channel_hash_byte(k)]) + os.urandom(34)) for n, k in CH.items()}
check(set(bad.values()) == {"drop"}, f"U4d junk that borrows a readable channel's tag is still stopped ({bad})")
check(onair(bytes.fromhex(enc("Quarry Ann", "ordinary words here", key="77" * 16))) == "drop", "U4e as is a channel you don't read")
m, g = unread_setup(None, guard_unread=False); check(judge(m, 40, False) == "allow" and not g.fg_over(40, 5, 1, True), "U5 no such flood: unreadable packets are spared too")
m, g = unread_setup(10, guard_direct=True); check(judge(m, 10, False) == "drop" and judge(m, 40, True) == "allow" and judge(m, 10, True, ptype=2) == "drop", "U6 both backstops together")
m, g = unread_setup(None, mode="monitor"); rl = {r["name"].split()[0]: r["then"]["action"] for r in g._build_flood()}; check(set(rl.values()) == {"log_only"} and len(rl) >= 2, f"U7 Monitor only logs ({rl})")
m, g = unread_setup(10); ids = {r["id"] for r in g._build_flood()}; check(ids <= g.fg_rule_ids(), "U8 every such rule is counted as FloodGuard's")
m, g = unread_setup(None, unscoped=0); check(not [r for r in g._build_flood() if "unscoped" in r["name"]], "U9 no no-region limit, no rule")
# --- repeat telemetry floods are held for longer each time
m, g = setup(); t = time.time(); k = "ptype:0:AB"; seen = []
for i in range(5):
    ttl = g._repeat_ttl(k, 0, 600, t); seen.append(ttl); g._repeat_held(k, ttl, 600, t); t += 3 * 3600
check(seen == [600, 3600, 43200, 86400, 86400], f"R1 longer each time ({seen})")
check(g._repeat_ttl(k, 0, 600, t + 3 * 86400) == 600, "R2 forgotten after two quiet days")
check(g._repeat_ttl("ptype:4:AB", 4, 600, t) == 600 and g._repeat_ttl("ptype:5:AB:1A", 5, 600, t) == 600, "R3 never adverts or messages")
m, g = setup(); t = time.time(); g._repeat_held(k, 600, 600, t); D2 = 2 * 86400
check(g._repeat_ttl(k, 0, 600, t + D2 - 1) == 3600 and g._repeat_ttl(k, 0, 600, t + D2) == 600, "R5 two-day window: just inside counts, just outside doesn't")
check(g._repeat_ttl("ptype:6:AB", 6, 600, t + 9) == 600 and g._repeat_ttl("ptype:0:CD", 0, 600, t + 9) == 600, "R6 another kind, or another repeater, is not affected")
check("flood_repeats" in open(sg.__file__).read() and len(g.flood_repeats[k]) == 1, "R7 one hold is counted once")
g.cfg["flood_repeat_longer"] = False; check(g._repeat_ttl(k, 0, 600, t) == 600, "R4 off: as before")
# --- old questions leave To review
now = time.time(); rows = [{"ts": now - a, "packet": f"p{i}", "sender": f"Quarry {i}", "text": f"quarry words number {i} here", "path": ["AB"], "channel": "Public",
                            "caught_by": c, "caught_source": "hop" if c else None, "caught_kind": "hop" if c else None, "campaign_senders": 0 if c else 3, "random": not c}
                           for i, (a, c) in enumerate([(3600, "x"), (90000, "x"), (3600, None), (8 * 3600, None)])]
def rev(**kw):
    g = guard(mock(), review_missed=True, **kw); g._q_rows = lambda *a, **k: (rows, "log"); return g, g.quarantine({"status": "review", "days": 3, "group": False})["counts"]
g, c = rev(); check(c["review"] == 2 and c["settled"] == 2, f"Q1 old questions leave by themselves ({c})")
check(c["held"] + c["letthrough"] == 4 and not g.labels and not g.spam_marked, "Q2 still in their own lists, nothing marked")
full = g.quarantine({"status": "held", "days": 3, "group": False})["rows"]; sent = g.quarantine({"status": "letthrough", "days": 3, "group": False})["rows"]
check({r["packet"] for r in full} == {"p0", "p1"} and {r["packet"] for r in sent} == {"p2", "p3"}, "Q4 settled questions can still be found, held apart from sent")
check(all(not r.get("label") for r in full + sent) and all(r["status"] == "held" for r in full) and len(rows) == 4, "Q5 none shows as answered, and the evidence is unchanged")
g, c = rev(review_settle=False); check(c["review"] == 4, "Q3 off: they wait for you")
# exact times
def one(age, caught, **kw):
    r = [{"ts": time.time() - age, "packet": "z1", "sender": "Quarry Zed", "text": "quarry words again here", "path": ["AB"], "channel": "Public", "caught_by": caught, "caught_source": caught and "hop",
          "caught_kind": caught and "hop", "campaign_senders": 0 if caught else 3, "random": not caught}]
    g = guard(mock(), review_missed=True, **kw); g._q_rows = lambda *a, **k: (r, "log"); return g.quarantine({"status": "review", "days": 3, "group": False})["counts"]["review"]
check([one(86400 + d, "x") for d in (-60, 60)] == [1, 0], "Q6 held: a minute before a day it still asks, a minute after it doesn't")
check([one(6 * 3600 + d, None) for d in (-60, 60)] == [1, 0], "Q7 sent anyway: the same at six hours")
check(one(-3600, "x") == 1, "Q8 a message from the future (a clock change) still asks")
# copies of one message with different ages, listed as one
def copies(ages, group=True, answer=None, **kw):
    r = [{"ts": time.time() - a, "packet": f"c{i}", "sender": f"Quarry {i}", "text": "quarry gravel for everyone tonight at the yard", "path": ["AB"], "channel": "Public",
          "caught_by": "x", "caught_source": "campaign", "caught_kind": "hop", "campaign_senders": 1, "random": False} for i, a in enumerate(ages)]
    g = guard(mock(), **kw); g._q_rows = lambda *a, **k: (r, "log")
    if answer is not None: g.labels[f"c{answer}"] = "spam"
    return g.quarantine({"status": "review", "days": 3, "group": group})
H = 3600
for grp in (True, False):
    q = copies([30 * H, 2 * H], grp); check(q["counts"]["review"] == 1 and q["counts"]["settled"] == 1 and len(q["rows"]) == 1, f"G1 an old copy doesn't settle a new one (grouped {grp}: {q['counts']['review']} {len(q['rows'])})")
    check(q["rows"][0]["packet"] == "c1", "G2 and the new one is what is asked about")
    q = copies([40 * H, 30 * H], grp); check(q["counts"]["review"] == 0 and not q["rows"], "G3 all old: nothing is asked")
    q = copies([30 * H, -2 * H], grp); check(q["counts"]["review"] == 1 and q["counts"]["settled"] == 1, "G4 a copy with a future time settles nothing early")
    q = copies([30 * H, 2 * H], grp, answer=0); check(q["counts"]["review"] == 0 and q["counts"]["settled"] == 0, "G5 answering a settled copy also answers the new one")
q = copies([30 * H, 25 * H, 23 * H]); check(q["counts"]["settled"] == 2 and q["counts"]["review"] == 1, "G6 a newer copy keeps only itself waiting")
# many floods at once
m, g = setup(); t = time.time()
for i in range(260): g._repeat_held(f"ptype:0:{i:04X}", 600, 600, t + i)
check(len(g.flood_repeats) == 200 and "ptype:0:0000" not in g.flood_repeats and "ptype:0:0103" in g.flood_repeats, "R8 at most 200 floods are remembered, the oldest forgotten first")
check(g._repeat_ttl("ptype:0:0000", 0, 600, t + 300) == 600 and g._repeat_ttl("ptype:0:0103", 0, 600, t + 300) == 3600, "R9 a forgotten one starts again at its usual hold")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
