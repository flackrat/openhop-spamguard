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
# --- room, clock changes, and a limit that starts, stops and starts again
g = setup()[1]
for sf in range(5, 13):
    for bw in (62500, 125000, 250000, 500000):
        g.radio = {"spreading_factor": sf, "bandwidth": bw, "coding_rate": 5, "preamble_length": 6}
        check(g.direct_air.maxlen * g.airtime_ms(6) >= g.FG_DIRECT_LEVEL * 10 * g.FG_DIRECT_SECONDS, f"E1 room for a flood of the smallest packets (SF{sf}, {bw / 1000:g} kHz)")
g = setup()[1]; g.radio = {"spreading_factor": 7, "bandwidth": 500000, "coding_rate": 5, "preamble_length": 8}; now = time.time(); one = g.airtime_ms(22); n = int(276000 / one)
g.direct_air.extend((now - 1799 + 1798 * i / n, one) for i in range(n)); t = time.perf_counter(); full = g._fg_direct_heavy(now, 0.0); t = time.perf_counter() - t
check(n > 15000 and full and len(g.direct_air) == n, f"E2 {n} small packets in half an hour: every one is still counted")
check(t < 0.5, f"E2b and adding them up is quick ({t * 1000:.0f} ms)")
class Clock:
    """time.time() and openHop's packets on a clock the test moves; everything else as in use"""
    def __init__(s, **kw):
        s.real = time.time; s.t = 1.8e9 + 1234; s.n = 0; s.due = {}; time.time = lambda: s.t; s.m, s.g = setup(**kw); s.m.packets = []; s.log = []
    def go(s, minutes, kinds, route=1):
        """kinds: {packet kind: percent of the radio's time}, for so many minutes, read a poll every five seconds"""
        one = s.g.airtime_ms(60)
        for _ in range(int(minutes * 12)):
            s.t += 5
            for j, (k, pc) in enumerate(kinds.items()):
                s.due[k] = s.due.get(k, 0) + pc * 50 / one
                while s.due[k] >= 1:
                    s.due[k] -= 1; s.n += 1; s.m.packets.append(dict(pkt(s.t - 4.9 + 0.01 * (s.n % 400), k), id=s.n, route=route))
            s.m.packets = [p for p in s.m.packets if p["timestamp"] > s.t - 2400]; s.g.poll_once()
            s.log.append((s.g.fg.get("limit"), list(s.g.fg.get("guards") or []), verdict(s.m, DM), round(sum(ms for _t, ms in s.g.direct_air) / 18000, 1)))
        return s.log[-int(minutes * 12):]
    def end(s): time.time = s.real
# set back 20 minutes, straight after a flood that then stops
c = Clock(); before = c.go(20, {DM: 45}); c.t -= 1200; after = c.go(40, {DM: 3}); c.end()
check(before[-1][0] and before[-1][1] == ["direct"], "E3 (a flood of direct messages is on)")
check(max(x[3] for x in after) <= 3.1 and all(x[0] is None and x[2] == "allow" for x in after[12 * 20:]), "E3b clock set back: the old flood isn't counted again when the clock gets there, and its limit ends")
check(after[-1][1] == [] and c.g.fg["guard_direct"] <= c.t - 1800, "E3c nor does the hold on direct messages last any longer for it")
# set back in ordinary traffic, with a real flood later
c = Clock(); c.go(20, {DM: 3}); c.t -= 1200; c.go(20, {DM: 3}); after = c.go(10, {DM: 45}); c.end()
check(after[-1][0] and after[-1][1] == ["direct"], "E3d a flood after that is limited as usual")
# small corrections and a jump forward, in the middle of a flood
for step in (-20, 20, 1200, 7200):
    c = Clock(); c.go(15, {DM: 45}); c.t += step; after = c.go(10, {DM: 45}); c.end()
    check(after[-1][:3] == (after[-1][0], ["direct"], "drop") and after[-1][0], f"E4 clock moved {step} s during a flood: still limited ten minutes on")
c = Clock(); c.go(15, {DM: 4, REQ: 3}); c.t += 7200; after = c.go(15, {DM: 4, REQ: 3}); c.end()
check(all(x[0] is None and x[2] == "allow" for x in after), "E4b a jump forward in ordinary traffic holds nothing")
# what is measured is the packet's own way of travelling, whether a limit is on or not
for route, counts in ((0, True), (1, True), (2, False), (3, False), (-1, False)):
    got = []
    for limit, on in ((None, True), (18, True), (18, False), (None, False)):
        g = setup(floodguard=on)[1]; g.fg["limit"] = limit; now = time.time()
        for i in range(50): g.fg_observe(dict(pkt(now - 100 + i, DM), route=route))
        got.append(len(g.direct_air))
    check(got == [50 if counts else 0] * 4, f"E5 route type {route}: {'counted' if counts else 'not counted'}, limit or no limit, FloodGuard on or off ({got})")
m, g = setup(); g.fg.update(limit=5); g.last_sync = 0; g.sync_pending = True; g.fg_decide = lambda *a, **k: False; g.fg["guard_direct"] = time.time(); g.poll_once()
way = lambda rt: PolicyEngine(m.policy["policy_engine"]).evaluate(P(24), {"route_type": rt, "payload_type": DM, "hop_count": 24, "local_transmission": False}).action
check([way(rt) for rt in (0, 1, 2, 3)] == ["drop", "drop", "allow", "allow"], "E5b and those are exactly the ones a flood limit can hold")
# direct messages already there before someone else's flood starts, stops and starts again
c = Clock(); c.go(35, {DM: 6, CHAN: 3}); one = c.g.airtime_ms(60)
a = c.go(12, {DM: 6, CHAN: 3, REQ: 30}); b = c.go(30, {DM: 6, CHAN: 3}); d = c.go(12, {DM: 6, CHAN: 3, REQ: 30}); c.end()
check(a[-1][0] and b[-1][0] is None and d[-1][0], "E6 (a limit starts, stops and starts again)")
check(all(x[2] == "allow" for x in a + b + d), "E6b ordinary direct messages get through all the way")
check(all(5.6 <= x[3] <= 6.4 for x in a + b + d), f"E6c and are measured the same throughout, none missed or counted twice ({min(x[3] for x in a + b + d)} to {max(x[3] for x in a + b + d)}%)")
# a flood of them already there before the limit, then gone, then back
c = Clock(); a = c.go(12, {DM: 45}); first = next(i for i, x in enumerate(a) if x[2] == "drop") * 5
b = c.go(50, {DM: 3}); d = c.go(12, {DM: 45}); again = next(i for i, x in enumerate(d) if x[2] == "drop") * 5; c.end()
check(first <= 300 and a[-1][1] == ["direct"], f"E7 a flood of direct messages is limited within five minutes ({first} s)")
check(b[-1][0] is None and b[-1][1] == [] and b[-1][2] == "allow", "E7b once it stops they get through again")
check(again <= 300 and d[-1][1] == ["direct"], f"E7c and if it comes back it is limited again just as soon ({again} s)")
# FloodGuard off for a while with a lighter, lasting flood on: what came in meanwhile still counts
c = Clock(floodguard=False); a = c.go(29, {DM: 18, REQ: 12}); c.g.cfg["floodguard"] = True; b = c.go(5, {DM: 18, REQ: 12}); c.end()
check(all(x[2] == "allow" for x in a) and b[-1][1] == ["direct"], "E8 switched on in the middle of one: limited without waiting another half hour")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
