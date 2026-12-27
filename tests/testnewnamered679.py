# Red team for the new-names hold (6.79.x): scope, changing scope, trusted and genuine newcomers during a flood,
# a flood that stops and resumes, missing route data, a restart during a hold, and a very large burst of names.
# Made-up names and messages only.
import time, logging, random
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
REG = ["Ada Test", "Ben Sample", "Cy Made-up", "Di Pretend"]
rnd = random.Random(11)
def nn(): return "".join(rnd.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(9))
def mk(n=14, hop=lambda i: "C4", newest=60, step=50, nopath=False):
    m = mock(); g = guard(m, floodguard=False); g.apply_settings({"mode": "protect"})
    t = time.time()
    for r in REG + [f"Regular {i}" for i in range(20)]: g.known[r] = [t - 12 * 86400, t - 3600, 40]
    for i in range(4):
        for k in range(2): m.add(REG[i], f"chat number {i}-{k} about the weather", ["6E", "2F"], ago=1700 - 20 * i - k)
    for i in range(n): m.add(nn(), f"made-up line {i}", [] if nopath else [hop(i), "9D", "E1"], ago=newest + step * (n - 1 - i))
    g.poll_once(); g.poll_once(); g.decide()
    return g, m
ev = lambda name, hop: sg.Event(time.time(), [hop, "AA"], name, "hello there", "Public")
notes = lambda g: sum(1 for n in g.activity if "Flood of new names" in n.get("msg", ""))
KEY = "newnames:Public"

# RT-04 / RT-08: one entry repeater carries the flood; genuine newcomers elsewhere pass, those through it are held
g, m = mk()
b = g.blocks.get(KEY)
check(b and b.get("via") == ["C4"], "scoped to the entry repeater")
check(not g.block_matches(b, ev("genuine newcomer", "6E")), "RT-08 a genuine newcomer through another repeater passes")
check(g.block_matches(b, ev("another newcomer", "C4")), "a newcomer through the flooded repeater is held")

# RT-06: someone SpamGuard knows, or a name you trusted, always passes, even through the flooded repeater
check(not g.block_matches(b, ev("Regular 3", "C4")), "RT-06 a known person passes through the flooded repeater")
g.allow_senders.add("Trusted Friend") if isinstance(g.allow_senders, set) else None
g.last_sync = 0; g.sync_pending = True; g.poll_once(); b = g.blocks[KEY]   # openHop is given the longer list
check(not g.block_matches(b, ev("Trusted Friend", "C4")) or not isinstance(g.allow_senders, set), "a trusted name passes")

# RT-05: the entry repeater changes during the flood; the scope follows, with one extra note and no stale scope
n0 = notes(g)
t = time.time()
for i in range(30): m.add(nn(), f"made-up later line {i}", ["77", "9D", "E1"], ago=10 + 10 * (29 - i))
g.poll_once(); g.decide(); g.decide()
b = g.blocks[KEY]
check(b.get("via") in (["77"], ["77", "C4"], ["C4", "77"]), "RT-05 scope follows the flood to the new repeater: %s" % b.get("via"))
check(notes(g) <= n0 + 1, "and a changed scope is noted once, not every cycle (%s then %s)" % (n0, notes(g)))

# RT-03: spread across many repeaters, the whole channel is held, as before
g3, _ = mk(hop=lambda i: "%02X" % (16 + i))
b3 = g3.blocks.get(KEY)
check(b3 is not None and not b3.get("via"), "RT-03 spread over many repeaters holds the whole channel")

# Incomplete route data: no pretended attribution, the whole channel is held and the reason claims no repeater
g4, _ = mk(nopath=True)
b4 = g4.blocks.get(KEY)
check(b4 is not None and not b4.get("via") and "through" not in b4.get("reason", ""), "missing route data: whole channel, no claim about a repeater")

# RT-09: the flood stops, the hold lapses; it resumes, a new hold starts with one note
g5, m5 = mk(newest=60)
check(KEY in g5.blocks, "RT-09 held while the flood goes on")
g5.blocks[KEY]["expires"] = time.time() - 1
for e in list(g5.events): e.ts -= 1500
g5.decide()
check(KEY not in g5.blocks, "the hold lapses once the flood has stopped")
n5 = notes(g5)
for i in range(4):
    for k in range(2): m5.add(REG[i], f"back again {i}-{k} chat about lunch", ["6E", "2F"], ago=400 - 20 * i - k)
for i in range(14): m5.add(nn(), f"{nn()} {nn()} second wave {i}", ["C4", "9D", "E1"], ago=30 + 20 * (13 - i))
g5.poll_once(); g5.decide(); g5.decide(); g5.decide()
check(KEY in g5.blocks or any(b["kind"] in ("hop", "route") for b in g5.blocks.values()), "a second wave is stopped again (by the new-names hold or a stronger rule)")
check(notes(g5) <= n5 + 1, "with at most one new-names note (%s then %s)" % (n5, notes(g5)))

# Restart during an active hold: the scope and the end time come back
g6, _ = mk()
exp = g6.blocks[KEY]["expires"]
g6._save_state(final=True)
g7 = sg.SpamGuard(dict(g6.file_cfg))
b7 = g7.blocks.get(KEY)
check(b7 is not None and b7.get("via") == ["C4"] and abs(b7["expires"] - exp) < 2, "a restart keeps the hold, its scope and its end time")

# Resource bound: a very large burst of unique new names is handled quickly and creates one hold, not thousands
t0 = time.time()
g8, _ = mk(n=3000, step=0.2)
took = time.time() - t0
check(len(g8.blocks) <= 10 and len(g8.events) <= 3000, "3000 unique new names: a handful of holds at most, events stay bounded (%d holds, %d events)" % (len(g8.blocks), len(g8.events)))
check(took < 60, "and the burst is processed in a sensible time (%.1f s)" % took)
check(len(g8.activity) < 50, "and does not flood Activity (%d notes)" % len(g8.activity))

print(f"testnewnamered679: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
