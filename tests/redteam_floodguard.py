# Red-team items 7 and 12 (8 Dec 2026): FloodGuard driven on one simulated clock with SpamGuard, judged by openHop's
# real policy engine. Observation only: no threshold is changed. Made-up codes, names and texts.
#   python3 redteam_floodguard.py OUT.json
import sys, os, json, time as _time, random, logging, collections
sys.path.insert(0, os.path.dirname(__file__))
from harness import sg, Mock, enc, PolicyEngine, guard, mock
logging.disable(logging.WARNING)
CLOCK = [1797000000.0]
_time.time = lambda: CLOCK[0]
RADIO = {"spreading_factor": 8, "bandwidth": 62500, "coding_rate": 8, "preamble_length": 16}   # as the live Pi (SF8, 62.5 kHz, 4/8)
R = random.Random(20261208)

def pkt(hops, length, route=1, ptype=2, dup=False, sent=True, payload=""):
    return {"id": os.urandom(6).hex(), "timestamp": CLOCK[0], "type": ptype, "route": route, "length": length, "rssi": -100,
            "snr": 2.0, "transmitted": sent, "is_duplicate": dup, "packet_hash": os.urandom(8).hex(),
            "original_path": json.dumps(["%02X" % R.randrange(256) for _ in range(hops)]), "payload": payload}

class P:
    def __init__(s, hops, ptype=2, payload=None):
        s.path = ["%02X" % R.randrange(256) for _ in range(hops)]
        s.payload = bytearray(payload or os.urandom(40)); s.transport_codes = [0, 0]
    def get_path_hashes_hex(s): return s.path
    def get_payload_type(s): return s._t
    def get_payload(s): return s.payload

def verdict(m, hops, ptype=2, route=1, payload=None, path=None):
    p = P(hops, ptype, payload); p._t = ptype
    if path: p.path = list(path)
    d = PolicyEngine(m.policy["policy_engine"]).evaluate(p, {"route_type": route, "payload_type": ptype, "hop_count": hops,
                                                             "local_transmission": False})
    return d.action

def fresh(**over):
    m = mock(); g = guard(m, known_min_msgs=3, **over); g.radio = dict(RADIO)
    g.refresh_openhop_info = lambda *a, **k: None
    # an ordinary learning period: a day of flood traffic from 1 to 7 hops, then FloodGuard ready and in Protect
    for i in range(400):
        CLOCK[0] += 200
        g.ingest([pkt(R.choice([1, 2, 2, 3, 3, 3, 4, 4, 5, 6, 7]), R.choice([40, 60, 90]))])
        if i % 30 == 0: g.fg_decide(CLOCK[0])
    g.fg.update(ready=CLOCK[0], learnt_at=CLOCK[0])
    g.apply_settings({"mode": "protect"})
    g.fg_decide(CLOCK[0]); g.last_sync = 0; g.sync_pending = True; g.poll_once()
    return m, g

def drive(m, g, seconds, gen, step=10, probe=(3, 6, 10, 20)):
    """Run 'seconds' of simulated time; gen(t) returns the packets heard in that step. Every step: FloodGuard decides,
    rules are synced to the mock openHop, and flood packets at several hop counts are judged by the real engine."""
    out = {"busy_max": 0.0, "share_at_max": None, "limit_first": None, "limit_min": None, "limit_at_t": None,
           "held_by_hops": collections.Counter(), "probes": collections.Counter(), "packets": 0, "airtime_ms": 0.0}
    t0 = CLOCK[0]
    while CLOCK[0] - t0 < seconds:
        ps = gen(CLOCK[0] - t0)
        for i, p in enumerate(ps):   # real packets have distinct receive times; FloodGuard counts each time once
            p["timestamp"] = CLOCK[0] - step + (i + 1) * step / (len(ps) + 1)
        out["packets"] += len(ps)
        out["airtime_ms"] += sum(g.airtime_ms(p["length"]) * (2 if p.get("transmitted") else 1) for p in ps)
        g.ingest(ps)
        ch = g.fg_decide(CLOCK[0])
        if ch:
            g.last_sync = 0; g.sync_pending = True
        g.poll_once()
        busy, share, n = g.fg_load(CLOCK[0])
        if busy > out["busy_max"]: out["busy_max"], out["share_at_max"] = round(busy, 1), round(share, 2)
        lim = g.fg.get("limit")
        if lim:
            out["limit_first"] = out["limit_first"] or lim
            out["limit_at_t"] = out["limit_at_t"] or round(CLOCK[0] - t0)
            out["limit_min"] = min(out["limit_min"] or 99, lim)
        for h in probe:
            if verdict(m, h) == "drop": out["probes"][h] += 1
        CLOCK[0] += step
    out["limit_end"] = g.fg.get("limit")
    out["load_end"] = [round(x, 2) for x in g.fg_load(CLOCK[0])]
    out["held_by_hops"] = dict(out["held_by_hops"]); out["probes"] = dict(out["probes"])
    out["airtime_s"] = round(out.pop("airtime_ms") / 1000, 1)
    return out

RES = {}
def item7():
    sc = {}
    # A. many very short flood packets vs B. fewer long ones, same 5 minutes, far away (20-30 hops)
    for name, rate, length in (("A short 20 B, 3/s", 3.0, 20), ("B long 200 B, 0.4/s", 0.4, 200), ("B2 long 200 B, 0.2/s", 0.2, 200),
                               ("A2 short 20 B, 1/s", 1.0, 20)):
        m, g = fresh()
        sc[name] = drive(m, g, 600, lambda t, r=rate, L=length: [pkt(R.randint(20, 30), L) for _ in range(int(r * 10) + (R.random() < (r * 10) % 1))])
    # C. repeated copies of the same packets (heard again) versus new ones, same airtime
    m, g = fresh()
    base = [pkt(R.randint(20, 30), 120) for _ in range(20)]
    def rep(t):
        out = []
        for _ in range(4):
            p = dict(R.choice(base)); p["timestamp"] = CLOCK[0]; p["is_duplicate"] = True; p["id"] = os.urandom(6).hex(); out.append(p)
        return out
    sc["C repeated copies 120 B, 0.4/s"] = drive(m, g, 600, rep)
    m, g = fresh()
    sc["C new packets 120 B, 0.4/s"] = drive(m, g, 600, lambda t: [pkt(R.randint(20, 30), 120) for _ in range(4)])
    # D. mixed types: adverts, channel text, path packets
    m, g = fresh()
    sc["D mixed types 0.5/s"] = drive(m, g, 600, lambda t: [pkt(R.randint(15, 30), R.choice([60, 110, 150]), ptype=R.choice([2, 4, 5, 8])) for _ in range(5)])
    # E. bursts then quiet: 50 s busy, 70 s quiet, repeated
    m, g = fresh()
    sc["E bursts 50 s on / 70 s off"] = drive(m, g, 1800, lambda t: [pkt(R.randint(20, 30), 180) for _ in range(6)] if (t % 120) < 50 else [])
    # F. just under and just over the busy level (15%): steady long flood packets at a calibrated rate
    ms = None
    for name, target in (("F just under 15% (13%)", 13.0), ("F just over 15% (17%)", 17.0)):
        m, g = fresh()
        ms = ms or g.airtime_ms(150) * 2
        per10 = target / 100 * 10000 / ms
        sc[name] = drive(m, g, 900, lambda t, k=per10: [pkt(R.randint(20, 30), 150) for _ in range(int(k) + (R.random() < k % 1))])
    # G. busy legitimate direct (routed) traffic, high airtime, no flood
    m, g = fresh()
    sc["G direct traffic 200 B, 0.5/s"] = drive(m, g, 600, lambda t: [pkt(R.randint(1, 4), 200, route=2) for _ in range(5)])
    # H. busy legitimate near flood traffic (club net, 2-4 hops), high airtime, scheduled every few seconds
    m, g = fresh()
    sc["H near legitimate flood 2-4 hops, 160 B, 0.6/s"] = drive(m, g, 900, lambda t: [pkt(R.randint(2, 4), 160) for _ in range(6)])
    RES["item7"] = sc

def item12():
    sc = {}
    key = sg.PUBLIC_CHANNEL_KEY
    ROUTE = {}
    def chan(sender, text, hops, sent=True, stable=False):
        p = pkt(hops, 60 + len(text), ptype=5, payload=enc(sender, text, key), sent=sent)
        if stable:   # a real person: the same way in and route each time
            p["original_path"] = json.dumps(ROUTE.setdefault(sender, ["%02X" % R.randrange(256) for _ in range(hops)]))
        return p
    def judge_text(m, sender, text, hops):
        return verdict(m, hops, ptype=5, payload=bytes.fromhex(enc(sender, text, key)), path=ROUTE.get(sender))
    def run(name, seconds, gen, texts):
        m, g = fresh()
        before_blocks = len(g.blocks)
        r = drive(m, g, seconds, gen)
        r["spamguard_holds"] = collections.Counter(b["kind"] for b in g.blocks.values())
        r["spamguard_holds"] = dict(r["spamguard_holds"])
        r["fg_limit"] = g.fg.get("limit")
        r["text_verdicts"] = {f"{s}|{h}": judge_text(m, s, t, h) for s, t, h in texts}
        r["flood_rule_ids"] = sorted(g.fg_rule_ids())
        r["sg_rules"] = sorted({str(x.get("name", "")).split(" ")[0] for x in m.policy["policy_engine"]["rules"] if str(x.get("name", "")).startswith("spamguard:") and not str(x.get("name", "")).startswith("spamguard:flood")})[:12]
        sc[name] = r
    SPAM = "Free boost for your node, join at boost-node example dot com"
    # (a) content spam with low airtime: one spam message every 30 s, nothing else busy
    run("a content spam, low airtime", 900, lambda t: [chan("X%05d" % R.randrange(99999), SPAM, R.randint(3, 6))] if int(t) % 30 == 0 else [],
        [("Z12345", SPAM, 4), ("Amy B", "Morning all from the hill", 3)])
    # (b) legitimate traffic, high airtime, far flood packets (not text): FloodGuard alone
    run("b legitimate high airtime", 900, lambda t: [pkt(R.randint(18, 28), 180) for _ in range(6)],
        [("Amy B", "Morning all from the hill", 3), ("Amy B", "Morning all from the hill", 22)])
    # (c) content spam with high airtime: the same spam text at 0.6/s from far away
    run("c content spam, high airtime", 900, lambda t: [chan("X%05d" % R.randrange(99999), SPAM, R.randint(18, 28)) for _ in range(6)],
        [("Z12345", SPAM, 4), ("Z12345", SPAM, 22), ("Amy B", "Morning all from the hill", 3)])
    # (d) many legitimate short messages: 20 people near by, one message every 10 s between them (about 3 each per 10 minutes)
    run("d many legitimate short messages", 900, lambda t: [chan("Pat %s" % R.choice("ABCDEFGHJKLMNPRSTVWX"), "%s %d" % (R.choice(["hi", "73", "ok", "copy", "yes"]), R.randint(1, 999)), 3, stable=True)],
        [("Pat A", "copy 12", 2)])
    # (e) repeated traffic with unusual content: the same odd message heard as many duplicates
    base = chan("Odd One", "QRV 145.500 ~~~ ### test test", 5)
    def dup(t):
        p = dict(base); p["timestamp"] = CLOCK[0]; p["is_duplicate"] = True; p["id"] = os.urandom(6).hex(); return [p, dict(p, id=os.urandom(6).hex())]
    run("e repeated unusual content", 900, dup, [("Odd One", "QRV 145.500 ~~~ ### test test", 5)])
    RES["item12"] = sc

if __name__ == "__main__":
    t = _time.perf_counter() if hasattr(_time, "perf_counter") else 0
    item7(); item12()
    json.dump(RES, open(sys.argv[1] if len(sys.argv) > 1 else "/dev/null", "w"), indent=1, default=str)
    for item, sc in RES.items():
        print("==", item)
        for k, v in sc.items():
            print(k, {x: v[x] for x in ("packets", "airtime_s", "busy_max", "share_at_max", "limit_first", "limit_at_t", "limit_min", "limit_end", "probes") if x in v},
                  {x: v[x] for x in ("spamguard_holds", "text_verdicts") if x in v})
