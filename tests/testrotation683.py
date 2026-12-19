# 6.83.0: from the 18 December review: a patient drip whose entry repeaters rotate gradually, drips just under and well
# under the lines, and an owner's trust decisions surviving a very large number of disposable names. Made-up names.
import time as _t, logging, random, os, glob
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
rnd = random.Random(8)
def nn(): return "".join(rnd.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(9))
_real = _t.time; CLOCK = [_real()]; _t.time = lambda: CLOCK[0]
def drip(per_hour, hours, hops):
    m = mock(); g = guard(m, floodguard=False, known_min_msgs=3); g.apply_settings({"mode": "protect"})
    regs = [f"Regular {i}" for i in range(24)]
    for x in regs: g.known[x] = [CLOCK[0] - 12 * 86400, CLOCK[0] - 3600, 40]
    d = dh = rh = 0; hold_min = 0
    for minute in range(hours * 60):
        CLOCK[0] += 60; evs = []
        if rnd.random() < 0.35: evs.append(("reg", rnd.choice(regs), f"chat {rnd.random()} about weather", [rnd.choice(["6E", "A1"]), "2F"]))
        if rnd.random() < per_hour / 60: evs.append(("drip", nn(), f"rant variant {rnd.random()} about things", [hops(minute), "9D"]))
        for kind, name, text, path in evs:
            h = any(g.block_matches(b, sg.Event(CLOCK[0], path, name, text, "Public")) for b in g.blocks.values())
            if kind == "reg": rh += h
            else: d += 1; dh += h
            m.add(name, text, path, ago=0)
        g.poll_once(); g.decide(); hold_min += bool(g.blocks)
    return g, d, dh, rh, hold_min
try:
    ROT = ["C4", "D5", "E6", "F7", "G8", "H9", "J1", "K2"]
    g, d, dh, rh, hm = drip(16, 4, lambda minute: ROT[(minute // 25) % 8])          # repeaters rotate every 25 minutes
    check(hm > 45 and dh > d * 0.25, f"R1 a drip with rotating entry repeaters is held for much of the time ({dh} of {d}, {hm} min)")
    check(rh == 0, f"R1 regulars are never held ({rh})")
    g, d, dh, rh, hm = drip(24, 3, lambda minute: "C4")                              # just over the slow line, one repeater
    check(hm > 30 and rh == 0, f"R2 a steady drip over the slow line is held and regulars pass ({hm} min, {rh} regulars held)")
    g, d, dh, rh, hm = drip(5, 4, lambda minute: "C4")                               # well under both lines
    check(rh == 0, f"R3 a trickle under the lines never holds a regular ({rh})")
finally:
    _t.time = _real
# the owner's trust decisions survive a very large number of disposable names
m = mock(); g = guard(m, floodguard=False); g.apply_settings({"mode": "protect"})
OP = [f"Q{i}Operator Pick" for i in range(30)]
for n in OP[:15]: g.allow_senders.add(n)
for n in OP[15:]: g.trust_on[n] = {"Public": _real()}
t0 = _real()
for r in range(14):
    for i in range(1500): m.add(nn(), f"line {i} {nn()} {nn()}", ["%02X" % rnd.randrange(256), "9D"], ago=3000 - r * 200 + i * 0.1)
    g.poll_once(); g.decide()
check(all(n in g.allow_senders for n in OP[:15]) and all(g.trusted_here(n, "Public") for n in OP[15:]), "R4 trust decisions survive 21,000 disposable names")
check(len(g.known) <= 20000 and len(g.blocks) <= 1100, f"R4 state stays bounded ({len(g.known)} people, {len(g.blocks)} holds)")
# trust kept whatever the order: decisions made before, during and after the churn all survive, and the saved copy is bounded
m = mock(); g = guard(m, floodguard=False); g.apply_settings({"mode": "protect"})
BEF = [f"Q{i}Before Pick" for i in range(8)]; DUR = [f"Q{i}During Pick" for i in range(8)]; AFT = [f"Q{i}After Pick" for i in range(8)]
for n in BEF: g.trust_on[n] = {"Public": _real()}
for r in range(10):
    for i in range(1500): m.add(nn(), f"line {i} {nn()} {nn()}", ["%02X" % rnd.randrange(256), "9D"], ago=3000 - r * 200 + i * 0.1)
    if r == 5:
        for n in DUR: g.trust_on[n] = {"Public": _real()}
    g.poll_once(); g.decide()
for n in AFT: g.trust_on[n] = {"Public": _real()}
g.poll_once(); g.decide()
check(all(g.trusted_here(n, "Public") for n in BEF + DUR + AFT), "R5 trust made before, during and after the churn all survives")
check(not any(n in g.allow_senders for n in BEF + DUR + AFT), "R5 none of it became trusted everywhere")
g._save_state(force=True); g._save_join()
sz = sum(os.path.getsize(f) for f in glob.glob(g.cfg["state_file"] + "*"))
check(sz < 20_000_000, f"R5 the saved copy stays bounded ({sz // 1000} KB)")
print(f"testrotation683: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
