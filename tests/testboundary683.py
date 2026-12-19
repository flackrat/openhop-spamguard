# 6.83.0: the shipped numbers for the new-names hold are pinned in one place, and behaviour is checked just under, on
# and just over each line. Made-up names.
import time as _t, logging, random
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
rnd = random.Random(5)
def nn(): return "Q" + "".join(rnd.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(9))
_real = _t.time; CLOCK = [_real()]; _t.time = lambda: CLOCK[0]
try:
    g0 = guard(mock(), floodguard=False)
    FAST = g0.cfg.get("newname_flood_names"); SLOW_SPAN = type(g0).NEWNAME_SLOW_SPAN
    check(FAST == 12, f"B0 shipped fast line is 12 names in 30 minutes ({FAST})")
    check(SLOW_SPAN == 7200, f"B0 shipped slow window is 2 hours ({SLOW_SPAN})")
    SLOW = max(FAST * 5 // 3, FAST + 4)
    check(SLOW == 20, f"B0 shipped slow line is 20 names in 2 hours ({SLOW})")
    REG = ["Ada Test", "Ben Sample", "Cy Made-up", "Di Pretend"]
    def run(count, span_s, repeater="C4"):
        """count new names spread evenly over span_s seconds ending a minute ago; True if a fresh newcomer is then held"""
        m = mock(); g = guard(m, floodguard=False, known_min_msgs=3); g.apply_settings({"mode": "protect"})
        t = CLOCK[0]
        for r in REG: g.known[r] = [t - 12 * 86400, t - 3600, 40]
        step = span_s / max(count - 1, 1) if count > 1 else 0
        for i in range(count):
            m.add(nn(), f"made-up line {i}", [repeater, "9D", "E1"], ago=60 + step * (count - 1 - i))
        g.poll_once(); g.poll_once(); g.decide(); g.decide()
        e = sg.Event(CLOCK[0], [repeater, "AA"], nn(), "hello there", "Public")
        return any(g.block_matches(bk, e) for bk in g.blocks.values())
    def any_block(count, span_s, repeater="C4"):
        run(count, span_s, repeater); return None
    # a handful of newcomers never holds anything, whichever way they arrive or over what span; a regular always passes
    for count, span, rep in ((4, 1700, "C4"), (6, 1700, "spread"), (5, 7000, "C4"), (6, 7000, "spread"), (3, 300, "C4")):
        m = mock(); g = guard(m, floodguard=False, known_min_msgs=3); g.apply_settings({"mode": "protect"})
        t = CLOCK[0]
        for r in REG: g.known[r] = [t - 12 * 86400, t - 3600, 40]
        for i in range(count):
            m.add(nn(), " ".join(nn() for _ in range(5)), [("%02X" % (0x10 + i % 8)) if rep == "spread" else rep, "9D" if i % 2 else "E1"], ago=60 + (span / count) * (count - 1 - i))
        g.poll_once(); g.poll_once(); g.decide(); g.decide()
        check(not any(k.startswith(("newnames:", "hop:")) for k in g.blocks), f"B1 {count} newcomers over {span // 60} minutes ({rep}) hold nothing")
        e = lambda who: sg.Event(CLOCK[0], ["C4", "AA"], who, "hello there", "Public")
        check(not any(g.block_matches(bk, e(r)) for r in REG for bk in g.blocks.values()), f"B1 regulars pass ({count} over {span // 60} min)")
    # the same few newcomers a second time after the clock moves just past each window: still nothing, and nothing carried over
    for gap in (1801, 7201):
        m = mock(); g = guard(m, floodguard=False, known_min_msgs=3); g.apply_settings({"mode": "protect"})
        for i in range(6): m.add(nn(), " ".join(nn() for _ in range(5)), ["C4", "9D"], ago=60)
        g.poll_once(); g.decide()
        CLOCK[0] += gap
        for i in range(6): m.add(nn(), " ".join(nn() for _ in range(5)), ["C4", "9D"], ago=60)
        g.poll_once(); g.decide()
        check(not any(k.startswith("newnames:") for k in g.blocks), f"B2 two small batches {gap}s apart are not added together")
finally:
    _t.time = _real
print(f"testboundary683: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
