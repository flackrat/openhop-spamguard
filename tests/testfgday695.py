# 6.95.0: FloodGuard over a whole day and then a flood, on a quiet mesh, a middling one and a busy one with long routes. Traffic is
# simulated a minute at a time, with what SpamGuard passes on heard again as openHop would. Made-up numbers throughout.
import logging, math, random, sys
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
CLOCK = [1798000000.0]; time.time = lambda: CLOCK[0]
RADIO = {"spreading_factor": 8, "bandwidth": 62500, "coding_rate": 8, "preamble_length": 16}
REQ, DM, ACK, ADV, STEP = 0, 2, 3, 4, 60
near = lambda: max(0, min(14, int(random.gauss(4, 1.8))))
far = lambda: max(0, min(40, int(random.lognormvariate(math.log(11), .5))))
def some(x): return int(x) + (random.random() < x % 1)
class Mesh:
    def __init__(s, busy, hops, seed):
        random.seed(seed); CLOCK[0] = 1798000000.0
        s.g = g = guard(mock(), mode="protect"); g.radio = dict(RADIO); g.refresh_openhop_info = lambda *a, **k: None
        g.fg["ready"] = True; s.busy, s.hops, s.one = busy, hops, g.airtime_ms(60)
    def run(s, hours, extra=None):
        """extra: (percent of the radio, function for how far each has come). Returns the share of the extra held back."""
        g, n, held = s.g, 0, 0
        for _ in range(int(hours * 60)):
            t0 = CLOCK[0]; per = STEP * 10 / s.one      # packets a minute for one percent of the radio
            pk = [(random.choice((DM, DM, ACK, REQ, REQ, ADV)), s.hops(), False) for _ in range(some(s.busy / 1.9 * per))]
            pk += [(REQ, extra[1](), True) for _ in range(some(extra[0] * per))] if extra else []
            random.shuffle(pk)
            for i, (kind, hops, mine) in enumerate(pk):
                CLOCK[0] = t0 + (i + .5) * STEP / len(pk)
                drop = g.fg_can_act() and g.fg_over(hops, kind, 1); n += mine; held += mine and drop
                g.fg_observe({"id": i, "timestamp": CLOCK[0], "type": kind, "route": 1, "length": 60, "rssi": -100, "snr": 2.0, "transmitted": not drop, "is_duplicate": False,
                              "packet_hash": "", "original_path": json.dumps(["AA"] * hops), "payload": "00" * 9})
            CLOCK[0] = t0 + STEP; g.fg_decide(CLOCK[0])
        return held / n if n else 0.0
FLOOD = (30, lambda: random.randint(18, 30))
for name, busy, hops in (("quiet", 5, near), ("middling", 9, near), ("busy, long routes", 17, far)):
    plain = Mesh(busy, hops, 3); plain.run(26); r0 = plain.g.fg_reach(); h0 = plain.run(1.5, FLOOD)
    for pct, dist in ((0.5, 62), (0.5, 35), (1.5, 45)):
        m = Mesh(busy, hops, 3); m.run(26, (pct, lambda: dist)); r1 = m.g.fg_reach(); h1 = m.run(1.5, FLOOD)
        check(h1 >= h0 - 0.05, f"{name}: a day with {pct}% of the radio from {dist} hops away changes nothing about a flood after it (normal distance {r0} to {r1}, held {h0:.0%} to {h1:.0%})")
    if busy == 5: check(r0 <= 9 and h0 > 0.9, f"{name}: the flood is stopped ({r0} hops, {h0:.0%})")
    print(f"      {name}: normal distance {r0}, a flood after an ordinary day held {h0:.0%}")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
