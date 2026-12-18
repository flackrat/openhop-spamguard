# Weak signals must not add up to a wrong hold: a known person or a genuine first-timer who shows several mild
# signs at once is passed. Made-up values only (6.81.0).
import time, logging, random
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
rnd = random.Random(8)
m = mock(); g = guard(m, floodguard=False, known_min_msgs=3); g.apply_settings({"mode": "protect"})
t = time.time()
for i in range(24): g.known[f"Regular {i}"] = [t - 12 * 86400, t - 3600, 40]
for i in range(6):
    for k in range(2): m.add(f"Regular {i}", f"weather chat {i}-{k} lovely day", ["6E", "2F"], ago=1700 - 20 * i - k)
# a real flood through one repeater, plus a text block and a repeater block already in force
for i in range(16): m.add("".join(rnd.choice("ABCDEFGHJKLMNPQRSTUVWXYZ0123456789") for _ in range(9)), f"flood line {i} different words", ["C4", "9D"], ago=300 - 15 * i)
g.poll_once(); g.poll_once(); g.decide()
g._add_block("text:weak", "text", "buy cheap mesh upgrades now", "test", "campaign", ttl=3600)
def held(name, text, hop="C4", ch="Public"):
    e = sg.Event(time.time(), [hop, "AA"], name, text, ch)
    return [k for k, b in g.blocks.items() if g.block_matches(b, e)]
check("newnames:Public" in g.blocks, "the flood hold is in force")
# a regular with every mild sign at once: through the flooded repeater, a new place, capitals and separators, short text, an odd symbol
check(not held("Regular 3", "ok £5 fine, see you at 10", "C4"), "a known person through the held repeater, short text with a symbol, passes")
check(not held("Regular 4", "NET CHECK-IN 73", "F7"), "a known person using capitals, from a never-used repeater, passes")
check(not held("Regular 5", "buy a mesh upgrade? cheap at the club shop"), "a known person whose words overlap a held text, passes")
# a genuine first-timer on a quiet repeater, with several mild signs, when no flood is on the channel
m2 = mock(); g2 = guard(m2, floodguard=False, known_min_msgs=3); g2.apply_settings({"mode": "protect"})
for i in range(24): g2.known[f"Regular {i}"] = [t - 12 * 86400, t - 3600, 40]
g2.decide()
for nm, tx in [("Ada Newcomer", "Hi all, first time here!"), ("JoJo-X7", "hello, testing 1 2 3"), ("Q4-Z7K_92A", "new node, any tips? £30 well spent")]:
    e = sg.Event(time.time(), ["F7", "AA"], nm, tx, "Public")
    check(not any(g2.block_matches(b, e) for b in g2.blocks.values()), f"a first-timer with mild signs passes when nothing is flooding ({nm})")
print(f"testweaksignals681: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
