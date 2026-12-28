# FloodGuard and direct messages: they lose their exemption only when they are a lot of traffic, not just a big share of a
# quiet spell. Packets go in the way openHop reports them and the rules are judged by its own engine. Made-up values.
import sys, logging
from harness import *
logging.disable(logging.WARNING)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
RADIO = {"spreading_factor": 8, "bandwidth": 62500, "coding_rate": 8, "preamble_length": 16}
DM, RECEIPT, PATH, CHAN, REQ = 2, 3, 8, 5, 0
class P:
    def __init__(s, hops):
        s.path = [os.urandom(1).hex().upper() for _ in range(hops)]; s.payload = bytearray(os.urandom(40)); s.transport_codes = [0, 0]
    def get_path_hashes_hex(s): return s.path
    def get_payload_type(s): return 5
    def get_payload(s): return s.payload
def setup(**kw):
    m = mock(); g = guard(m, known_min_msgs=3, **kw); g.radio = dict(RADIO); g.refresh_openhop_info = lambda *a, **k: None
    g.fg_can_act = lambda: True; g.fg["ready"] = True; return m, g
def pkt(ts, ptype, sent=False, hops=20):
    return {"id": os.urandom(6).hex(), "timestamp": ts, "type": ptype, "route": 1, "length": 60, "rssi": -100, "snr": 2.0, "transmitted": sent,
            "is_duplicate": False, "packet_hash": os.urandom(8).hex(), "original_path": json.dumps([os.urandom(1).hex().upper() for _ in range(hops)]), "payload": "FF" * 30}
def traffic(g, amounts, now, sent=False, span=280):
    """amounts: {packet kind: percent of the radio's time it takes as heard, over the span}"""
    one = g.airtime_ms(60); rows = []
    for j, (k, pc) in enumerate(amounts.items()):
        n = round(pc * span * 10 / one); rows += [pkt(now - span + span * (i + 0.5) / n + j * 0.013, k, sent) for i in range(n)]
    for p in sorted(rows, key=lambda p: p["timestamp"]): g.fg_observe(p)
def run(amounts, sent=False, span=280, **kw):
    m, g = setup(**kw); now = time.time(); traffic(g, amounts, now, sent, span)
    g.fg.update(limit=18, since=now - 7200, last_step=now); g.fg_decide(now)   # a flood limit already on, as in a long busy spell
    g.last_sync = 0; g.sync_pending = True; keep = g.fg_decide; g.fg_decide = lambda *a, **k: False; g.poll_once(); g.fg_decide = keep
    return m, g, now
def verdict(m, ptype, hops=24):
    return PolicyEngine(m.policy["policy_engine"]).evaluate(P(hops), {"route_type": 1, "payload_type": ptype, "hop_count": hops, "local_transmission": False}).action
# an ordinary busy spell: people's messages are most of it, but direct messages take little time themselves
m, g, now = run({DM: 7, RECEIPT: 1, PATH: 3, CHAN: 12, REQ: 8})
check(g.fg.get("limit") and g.fg["guards"] == ["unread"] and [verdict(m, t) for t in (DM, RECEIPT, PATH)] == ["allow"] * 3, f"D1 an ordinary busy spell: direct messages and their receipts get through ({g.fg['guards']})")
check(verdict(m, REQ) == "drop" and not g.fg_over(24, DM, 1), "D2 telemetry is still held, and the counts agree with the rules")
m, g, now = run({DM: 12, REQ: 6})
check(g.fg.get("limit") and g.fg["guards"] == [] and verdict(m, DM) == "allow", "D3 two thirds of the traffic, but not a lot of it: spared")
m, g, now = run({DM: 24, REQ: 20})
check(g.fg["guards"] == [] and verdict(m, DM) == "allow", "D3b nor does one busy clump end it: ordinary messages come in clumps")
# a real flood of them
m, g, now = run({DM: 45, REQ: 5})
check(g.fg["guards"] == ["direct"] and [verdict(m, t) for t in (DM, RECEIPT, PATH)] == ["drop"] * 3 and verdict(m, DM, 5) == "allow", "D4 a heavy flood of direct messages is limited at once, near ones pass")
m, g, now = run({DM: 20, REQ: 4})
check(g.fg["guards"] == ["direct"], "D4a so is a smaller one that is nearly all there is")
m, g, now = run({DM: 18, REQ: 12}, span=1790)
check(g.fg["guards"] == ["direct"], "D4b a lighter one that keeps going is limited too")
m, g, now = run({DM: 11, PATH: 1, CHAN: 12, REQ: 6}, span=1790)
check(g.fg["guards"] == ["unread"] and verdict(m, DM) == "allow", "D4c the busiest ordinary half hour is not")
m, g, now = run({DM: 15, RECEIPT: 10, PATH: 12, REQ: 4})
check(g.fg["guards"] == ["direct"], "D5 receipts and paths count as part of it")
m, g, now = run({DM: 38, CHAN: 20, REQ: 6})
check(g.fg["guards"] == ["direct", "unread"], "D6 a flood split between the two kinds, both large: both limited")
m, g, now = run({DM: 9, CHAN: 25, REQ: 4})
check(g.fg["guards"] == ["unread"] and verdict(m, DM) == "allow", "D7 a flood of unreadable channel packets doesn't take direct messages with it")
m, g, now = run({DM: 35, REQ: 55})
check(g.fg["guards"] == [] and verdict(m, DM) == "allow" and verdict(m, REQ) == "drop", "D8 a lot of them inside someone else's bigger flood: spared, as before")
# the boundaries, set directly: percent of the last five and thirty minutes
def heavy(five=0.0, thirty=0.0, share=0.5, **kw):
    g = setup(**kw)[1]; now = time.time()
    g.direct_air.extend([(now - 1500, (thirty - five / 6) * 18000), (now - 60, five * 3000)]); return g._fg_direct_heavy(now, share)
check([heavy(five=x) for x in (29.9, 30.1)] == [False, True] and [heavy(thirty=x) for x in (14.9, 15.1)] == [False, True], "D9 boundaries: 30% of five minutes, or 15% of half an hour")
check([heavy(five=x, share=.7) for x in (14.9, 15.1)] == [False, True] and not heavy(five=29.9, share=.69), "D9b or 15% of five minutes at 70% of the traffic")
check([heavy(thirty=x, flood_busy_percent=10) for x in (9.9, 10.1)] == [False, True], "D10 your own lower busy level is used instead")
check(heavy(thirty=15.1, flood_busy_percent=40), "D11 a higher one doesn't make room for a bigger flood")
def edge(*rows, share=1.0):
    g = setup()[1]; now = time.time(); g.direct_air.extend((now - ago, ms) for ago, ms in rows); return g._fg_direct_heavy(now, share), len(g.direct_air)
check(edge((299, 46000)) == (True, 1) and edge((301, 46000)) == (False, 1), "D11b five minutes is five minutes, to the second")
check(edge((1799, 271000), share=0) == (True, 1) and edge((1801, 271000), share=0) == (False, 0), "D11c and so is the half hour; anything older is dropped")
check(edge((-60, 9e5))[0] is False, "D11d a packet from the future (a clock change) doesn't count yet")
def steady(offset):
    """a flood of 25 packets a minute that starts at any point in a minute: seconds until it is seen as heavy"""
    g = setup()[1]; t0 = 1.8e9 + offset; one = g.airtime_ms(60)
    for i in range(400):
        g.direct_air.append((t0 + i * 2.4, one))
        if g._fg_direct_heavy(t0 + i * 2.4, 1.0): return i * 2.4
seen = [steady(o) for o in (0, 1, 29, 58, 59.9)]
check(max(seen) - min(seen) < 0.01 and seen[0] < 240, f"D11e where in the minute it starts makes no difference ({seen})")
# what this repeater's own companions send
def own(ptype):
    g = setup()[1]; now = time.time()
    for i in range(300): g.fg_observe(dict(pkt(now - 280 + i * 0.9, ptype, True, 0), rssi=0, snr=0))
    return g
for t in (DM, RECEIPT, PATH):
    g = own(t); check(not g.direct_air and g.fg_load(time.time())[0] > 40, f"D11f your own companions' packets (type {t}) don't count as a flood, but do count towards how busy the radio is")
for t in (RECEIPT, PATH):
    m, g, now = run({t: 45, REQ: 5}); check(g.fg["guards"] == ["direct"] and [verdict(m, x) for x in (DM, RECEIPT, PATH)] == ["drop"] * 3, f"D11g a flood of type {t} alone is limited like direct messages")
# odd settings and odd rows
check([heavy(thirty=x, flood_busy_percent=5) for x in (4.9, 5.1)] == [False, True] and [heavy(thirty=x, flood_busy_percent=0) for x in (14.9, 15.1)] == [False, True], "D11h the lowest busy level, and none at all")
g = setup()[1]; now = time.time()
for bad in ({"timestamp": None}, {"timestamp": "x"}, {"timestamp": 0}, {"length": None}, {"length": 0}, {"length": -5}, {"length": "x"}): g.fg_observe(dict(pkt(now, DM), **bad))
check(sum(ms for _t, ms in g.direct_air) == 0, "D11i rows with no usable time or length add nothing")
g = setup()[1]; g.radio = {}; g.fg_observe(pkt(time.time(), DM)); check(not g._fg_direct_heavy(time.time(), 1.0), "D11j nor do any while the radio's settings are unknown")
# passing them on doubles their airtime; that must not be what ends their exemption
m, g, now = run({DM: 12, REQ: 2}, sent=True)
check(g.fg["busy_now"] > 25 and g.fg["guards"] == [], f"D12 counted as heard, not as heard and sent ({g.fg['busy_now']}% busy)")
# it ends by itself, and a restart starts it afresh: if the flood is still there, it is limited again
m, g, now = run({DM: 45, REQ: 5}); check(g._fg_guard_on("direct", now + 1799) and not g._fg_guard_on("direct", now + 1801), "D13 it ends half an hour after the last sign")
g._save_join(); g._save_state(force=True); g._save_join(); g2 = sg.SpamGuard(dict(g.file_cfg)); g2.radio = dict(RADIO); g2.fg_can_act = lambda: True
before = g2.fg.get("limit"), DM in g2.fg_spared(); now = time.time() + 1; traffic(g2, {DM: 45, REQ: 5}, now, span=200); g2.fg_decide(now)
check(before == (18, True) and g2.fg["guards"] == ["direct"], f"D14 after a restart a flood that is still there is limited again ({before} {g2.fg['guards']})")
# a lighter flood that needs the whole half hour is not forgiven by a restart: the packets are read back from openHop
m, g, now = run({DM: 18, REQ: 12}, span=1790); one = g.airtime_ms(60); now = time.time()
m.packets = [pkt(now - 1790 + i * one / 180, DM) for i in range(int(1780 * 180 / one))] + [pkt(now - 1790 + i * one / 120 + 0.01, REQ) for i in range(int(1780 * 120 / one))]
g._save_join(); g._save_state(force=True); g._save_join(); g4 = sg.SpamGuard(dict(g.file_cfg)); g4.radio = dict(RADIO); g4.fg_can_act = lambda: True; g4.refresh_openhop_info = lambda *a, **k: None
polls = 0
while polls < 10 and g4.fg.get("guards") != ["direct"]: g4.poll_once(); polls += 1
check(g4.fg["guards"] == ["direct"] and polls <= 3, f"D14b a restart in the middle of a lighter flood ({len(m.packets)} packets, {polls} checks, {g4.fg.get('guards')})")
g3 = setup()[1]; g3.fg["guard_direct"] = time.time() - 1700; now = time.time(); traffic(g3, {DM: 7, CHAN: 12, REQ: 5}, now); g3.fg_decide(now)
check(g3.fg["guards"] == ["direct", "unread"] and not g3._fg_guard_on("direct", now + 200), "D15 an exemption lost before the update comes back when its half hour is up; ordinary traffic doesn't renew it")
m, g, now = run({DM: 45, REQ: 5}, flood_spare_messages=False)
check(g.fg["guards"] == [] and verdict(m, DM) == "drop", "D16 with the exemption switched off: as before")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
