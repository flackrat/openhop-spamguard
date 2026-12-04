# The fixed made-up regression set (regressionset.py) run through replay.py at the default level, with the figures
# reported per release: spam caught, genuine held, and the detection delay (how long a campaign ran before its first
# message was held). The limits below are floors and ceilings, not goals. A later change that loses spam or holds more
# genuine messages shows up here. Made-up names and text only.
import logging, statistics, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from regressionset import make
import replay
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)

msgs, camp = make()
caught, g = replay.run([dict(m) for m in msgs], {"level": 50}, {}, quiet_step=60, known_at_start=False)
held = {i for i in range(len(msgs)) if caught.get(f"r{i}", (None,))[0]}
spam = [i for i, m in enumerate(msgs) if m["kind"] == "spam"]
genuine = [i for i, m in enumerate(msgs) if m["kind"] == "genuine"]
cost = [i for i, m in enumerate(msgs) if m["kind"] == "cost"]
sp_held = [i for i in spam if i in held]
ge_held = [i for i in genuine if i in held]
by = {}
for i in spam:
    c = msgs[i]["campaign"]; by.setdefault(c, [0, 0]); by[c][1] += 1; by[c][0] += i in held
delay = {}
for c, t0 in camp.items():
    first = [msgs[i]["ts"] for i in spam if msgs[i]["campaign"] == c and i in held]
    delay[c] = round(min(first) - t0) if first else None
print(f"regression set: {len(msgs)} messages, {len(spam)} spam, {len(genuine)} genuine, {len(cost)} known-cost newcomer")
print(f"  spam held {len(sp_held)}/{len(spam)}: " + ", ".join(f"{c} {a}/{b}" for c, (a, b) in sorted(by.items())))
print(f"  genuine held {len(ge_held)}/{len(genuine)}; known-cost newcomer held {sum(i in held for i in cost)}/{len(cost)}")
print("  detection delay in seconds: " + ", ".join(f"{c} {d if d is not None else 'not measured'}" for c, d in sorted(delay.items())))
check(len(sp_held) >= 0.7 * len(spam), f"most of the spam is held: {len(sp_held)} of {len(spam)}")
check(all(a >= 1 for a, b in by.values()), f"every campaign is caught at some point: {by}")
check(len(ge_held) == 0, f"no genuine message is held: {[(msgs[i]['sender'], msgs[i]['text'][:40]) for i in ge_held]}")
check(all(d is not None for d in delay.values()), f"every campaign has a measured delay: {delay}")
check(statistics.median([d for d in delay.values() if d is not None] or [0]) <= 3600, f"the median campaign is held within the hour: {delay}")
labelled = [dict(m) for m in msgs]
d = replay.detection_delay(labelled, caught)
check(d["groups"] >= 3 and d["measured"] >= 3 and d["median_s"] is not None, f"the replay reports a detection delay from marked spam: {d}")
nothing = replay.detection_delay(labelled, {})
check(nothing["measured"] == 0 and nothing["median_s"] is None and nothing["never_held"] == nothing["groups"],
      f"with nothing held it says not measured, not zero: {nothing}")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
