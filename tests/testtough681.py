# Rule allowance under pressure (6.81.0): a flood of low-value automatic blocks must not crowd out standing rules,
# your own blocks, a lockdown or an important repeater block, and the operator is told what was left out. Made-up values.
import logging, time
from harness import *
logging.disable(logging.WARNING)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
m = mock(); g = guard(m, max_total_rules=24, wardrive_block=True)
g.fg.update(ready=time.time(), limit=12, since=time.time(), last_step=time.time())
for i in range(80): g._add_block(f"text:{i}", "text", f"buy cheap mesh upgrades now number {i:03d}", "test", "campaign", ttl=3600)
g._add_block("text:mine", "text", "my own block of a made up phrase", "manual", "manual", ttl=3600)
g.blocks["text:mine"]["source"] = "manual"
for i in range(6):
    g._add_block(f"suffix:{i}", "suffix", [f"{i:02X}", "2F"], "test", "rotation", ttl=3600); g.blocks[f"suffix:{i}"]["allow_ids"] = {}
g._add_block("hop:ZZ", "hop", "ZZ", "test", "hop", ttl=3600)
main, tail = g.build_rule_sets(); allr = main + tail; names = [r["name"] for r in allr]
check(len(allr) <= 24, f"never above the limit ({len(allr)})")
check(any("wardriving" in n for n in names), "standing wardriving rule kept")
check(sum("floodguard" in n for n in names) == 3, "FloodGuard rules kept")
check(any("known-people" in n for n in names), "known-people rule kept")
check(any("my own block" in n or "text:mine" in n or "yours" in n for n in names), "your own block is kept ahead of automatic ones")
check(any("ZZ" in n for n in names), "the repeater block added last is kept")
check(any("Rule limit" in str(a) for a in g.activity), "the operator is told blocks were left out")
# the same pressure again: results are stable, not shuffled
main2, tail2 = g.build_rule_sets()
check([r["name"] for r in main2 + tail2] == names, "the same blocks win each time")
print(f"testtough681: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
