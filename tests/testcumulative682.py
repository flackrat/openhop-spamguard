# 6.82.0: a standing set of attacks from earlier releases, rerun against every build. Each one is an attacker who knows
# the earlier defences: one repeater flood, a spread flood, a slow drip, a flood that moves, look-alike lettering,
# a restart mid-hold. Regulars must always pass. Made-up names and messages only. Add a case whenever a new evasion is found.
import time, logging, random
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
REG = ["Ada Test", "Ben Sample", "Cy Made-up", "Di Pretend"]
rnd = random.Random(23)
def nn(): return "".join(rnd.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(9))
LOOK = str.maketrans({"a": "\u0430", "e": "\u0435", "o": "\u043e", "p": "\u0440", "c": "\u0441"})
def build(names, hop, step=20, varied=False):
    m = mock(); g = guard(m, floodguard=False, known_min_msgs=3); g.apply_settings({"mode": "protect"})
    t = time.time()
    for r in REG: g.known[r] = [t - 12 * 86400, t - 3600, 40]
    for i, r in enumerate(REG):
        for k in range(3): m.add(r, f"chat {i}-{k} about the weather", ["6E", "2F"], ago=1700 - 20 * i - k)
    n = len(names)
    for i, name in enumerate(names): m.add(name, (" ".join(nn() for _ in range(6)) if varied else f"made-up line {i}"), [hop(i), "9D", "E1"], ago=60 + step * (n - 1 - i))
    g.poll_once(); g.poll_once(); g.decide(); g.decide()
    return g, m
ev = lambda name, hop: sg.Event(time.time(), [hop, "AA"], name, "hello there", "Public")
KEY = "newnames:Public"
def held(g, name, hop): return any(g.block_matches(b, ev(name, hop)) for b in g.blocks.values())
def regulars_pass(g, hop): return not any(held(g, r, hop) for r in REG)
# 1. one entry repeater
g, m = build([nn() for _ in range(24)], lambda i: "C4")
check(held(g, nn(), "C4"), "C1 one-repeater flood is held there")
check(regulars_pass(g, "C4"), "C1 regulars pass through the flooded repeater")
# 2. flood spread over many repeaters
g, m = build([nn() for _ in range(40)], lambda i: "%02X" % (0x10 + i % 8))
check(len(g.blocks) > 0, "C2 a spread flood is held")
check(regulars_pass(g, "6E"), "C2 regulars still pass")
# 3. slow drip just above the line
g, m = build([nn() for _ in range(14)], lambda i: "C4", step=120)
check(regulars_pass(g, "C4"), "C3 a slow drip never holds regulars")
# 4. look-alike lettering: same flood, names mixed with look-alike letters
g, m = build([nn().translate(LOOK) for _ in range(24)], lambda i: "C4")
check(held(g, nn(), "C4"), "C4 look-alike names still count as new names")
check(regulars_pass(g, "C4"), "C4 regulars pass")
# 5. below the line: a few genuine newcomers, each with their own words, through different repeaters. Every one of their
# own messages must pass (the standing rule against copies under other names never holds the original sender),
# nothing is trusted or blocked on their account, and no new-names or route hold forms.
names5 = [nn() for _ in range(5)]
g, m = build(names5, lambda i: ["C4", "D5", "E6", "F7", "A1"][i], varied=True)
own = [e for e in g.events if e.sender in names5]
check(len(own) == 5, "C5 all five newcomer messages were seen")
check(all(not any(g.block_matches(b, e) for b in g.blocks.values()) for e in own), "C5 each newcomer's own message passes every hold and block")
check(not any(b["kind"] in ("newnames", "hop", "lockdown") for b in g.blocks.values()), "C5 no new-names, route or lockdown hold")
check(not any(n in g.trust_on or n in g.allow_senders for n in names5), "C5 nobody was trusted by accident")
# 5b. the same newcomers during an active flood through one repeater: those through other repeaters still pass
g, m = build([nn() for _ in range(24)] + names5, lambda i: "C4" if i < 24 else ["6E", "A1", "B2", "D5", "E6"][i - 24], varied=True)
own = [e for e in g.events if e.sender in names5]
check(any(g.blocks.values()) and all(not any(g.block_matches(b, e) for b in g.blocks.values()) for e in own), "C5b newcomers through other repeaters pass during a flood")
# 6. a restart during a hold keeps it
g, m = build([nn() for _ in range(24)], lambda i: "C4")
g._save_join(); g._save_state(force=True); g._save_join()
g2 = sg.SpamGuard(dict(g.file_cfg))
check(held(g2, nn(), "C4"), "C6 the hold survives a restart")
check(regulars_pass(g2, "C4"), "C6 regulars pass after the restart")
# 7. patient drip over hours, clock stepped a minute at a time: about 14 new names an hour from rotating repeaters
import time as _t
_real = _t.time; CLOCK = [_real()]; _t.time = lambda: CLOCK[0]
try:
    r = random.Random(4); m = mock(); g = guard(m, floodguard=False, known_min_msgs=3); g.apply_settings({"mode": "protect"})
    regs = [f"Regular {i}" for i in range(24)]
    for x in regs: g.known[x] = [CLOCK[0] - 12 * 86400, CLOCK[0] - 3600, 40]
    held_drip = drip = reg_held = 0; hold_min = 0
    for minute in range(240):
        CLOCK[0] += 60; evs = []
        if r.random() < 0.35: evs.append(("reg", r.choice(regs), f"chat {r.random()} about weather", [r.choice(["6E", "A1"]), "2F"]))
        if r.random() < 14 / 60: evs.append(("drip", nn(), f"rant variant {r.random()} about things", [r.choice(["C4", "D5", "E6", "F7"]), "9D"]))
        for kind, name, text, path in evs:
            h = any(g.block_matches(b, sg.Event(CLOCK[0], path, name, text, "Public")) for b in g.blocks.values())
            if kind == "reg": reg_held += h
            else: drip += 1; held_drip += h
            m.add(name, text, path, ago=0)
        g.poll_once(); g.decide()
        hold_min += bool(g.blocks)
    check(hold_min > 60 and held_drip > drip * 0.3, f"C7 a patient drip is held for much of the time ({held_drip} of {drip}, {hold_min} min)")
    check(reg_held == 0, f"C7 regulars are never held during it ({reg_held})")
finally:
    _t.time = _real
print(f"testcumulative682: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
