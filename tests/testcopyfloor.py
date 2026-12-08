# 6.66.0: with the Experimental hop floor for copied names (copy_far_only), copies of a held name that pass because
# their route is shorter than the floor must not be learnt as the person's way in or usual hop count; otherwise the
# copier, moving closer, rewrites who the person is. Made-up names and codes only.
import logging
from harness import *
logging.disable(logging.WARNING)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
def sync(g): g.last_sync = 0; g.sync_pending = True; g.poll_once()
words = ["morning", "weather", "antenna", "coffee", "radio", "garden", "football", "traffic", "lunch", "repeater", "solar"]
TAIL = ["82", "A6", "5D", "C1", "3C", "79", "26", "07"]
def run(floor_on):
    m = mock(); g = guard(m, floodguard=False, known_min_msgs=3, known_min_minutes=60, spoof_watch=True, copy_far_only=floor_on)
    for i in range(8):
        m.add("Ann Hill", f"{words[i]} {words[(i*3)%11]} chat {i}", ["07"] if i % 3 else ["07", "3B"], ago=6600 - i * 700)
    g.apply_settings({"mode": "protect"}); sync(g)
    before_homes = dict(g.homes.get("Ann Hill", {})); before_near = list(g.near.get(g.name_family("Ann Hill")) or [])
    m.add("Ann Hill", "hello", ["F1"] + TAIL, ago=0); sync(g)
    held = any(b["kind"] == "imposter" and b.get("who") == "Ann Hill" for b in g.blocks.values())
    for n in (7, 5, 4, 3, 2):
        m.add("Ann Hill", f"copy at {n} hops", ["F1"] + TAIL[-(n - 1):], ago=0); sync(g)
    return g, held, before_homes, before_near
g, held, bh, bn = run(True)
check(held, "the far copy is held")
check("F1" not in g.homes.get("Ann Hill", {}), "copies under the floor are not learnt as a way in: %s" % g.homes.get("Ann Hill"))
check(list(g.near.get(g.name_family("Ann Hill")) or []) == bn, "nor as her usual hop count")
check(g._usual_hops("Ann Hill") is not None and g._usual_hops("Ann Hill") <= 2, "she is still counted as local")
b = next(b for b in g.blocks.values() if b["kind"] == "imposter" and b.get("who") == "Ann Hill")
check(int(b["min_hops"]) == 9, "the floor stays where the held copy set it")
# Her own messages by her usual way in are still learnt
m = g.api if hasattr(g, "api") else None
n0 = g.homes["Ann Hill"].get("07", 0)
e_ok = not g._under_copy_floor(type("E", (), {"path": ["07"], "sender": "Ann Hill"})())
check(e_ok, "a message by her usual way in is not under the floor (F1 not on its route)")
# With the setting off nothing here changes: the floor check never applies
g2, held2, _, _ = run(False)
check(not g2._under_copy_floor(type("E", (), {"path": ["F1", "07"], "sender": "Ann Hill"})()), "setting off: the check never applies")
print(f"{ok} passed, {fail} failed")
import sys; sys.exit(1 if fail else 0)
