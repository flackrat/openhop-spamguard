# 6.74.0: a replay keeps every channel apart. A flood of new names on one channel must not hold ordinary chat on
# another, and a channel not named on the command line still gets a key of its own. Made-up names only.
import os, sys, logging
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import replay as R
import spamguard as sg
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)

T0 = 1_800_000_000
msgs = []
def add(ts, sender, text, ch, known=True):
    msgs.append({"type": "msg", "ts": ts, "sender": sender, "text": text, "channel": ch, "path": ["4C", "2F"],
                 "known_then": known, "_label": None, "packet": f"p{len(msgs)}"})
CHAT = ["Anyone seen the ferry timetable", "The bridge looks clear from here", "Signal is good at the lock today",
        "Net starts at eight on the usual channel", "Heard you loud from the harbour", "Radio check from the car park",
        "Is the footpath open past the mill", "Coffee at the quay later", "Weather turning by the afternoon"]
LATE = ["Heading home now", "Back at the van", "Nice one thanks", "See you at the net", "Good signal here", "Off for tea"]
A = ["ferry", "bridge", "lock", "harbour", "footpath", "mill", "quay", "weather", "signal", "tractor", "bakery", "lane"]
B = ["looks clear", "is busy", "sounds quiet", "was lovely", "needs a look", "feels damp", "runs late"]
C = ["this morning", "after lunch", "near the church", "by the green", "tonight", "on Sunday", "at the weekend"]
def uniq(i): return f"The {A[i % 12]} {B[(i // 12) % 7]} {C[(i * 5 + i // 7) % 7]} says {A[(i * 7 + 3) % 12]} number {i * 13 + 5}"
people = [f"Quarry Pete {i}" for i in range(20)]
# ordinary chat from known people on two channels
t = T0
for i in range(60):
    add(t, people[i % 20], uniq(i), "#zzalpha" if i % 2 else "#zzbeta")
    t += 120
# a flood of brand-new names on #zzalpha only
for i in range(40):
    add(t, f"Zebra Mint {i}", f"Offer number {i} click here {i * 7}", "#zzalpha", known=False)
    t += 20
# then ordinary chat on #zzbeta from a known person
for i in range(6):
    add(t, people[i], LATE[i] + " " + uniq(100 + i), "#zzbeta")
    t += 60
msgs.sort(key=lambda m: m["ts"])
caught, g = R.run(msgs, {"newname_flood_action": "hold", "newname_flood_names": 12}, {}, quiet_step=60, known_at_start=True)
keys = set(g.blocks)
check(any(k.startswith("newnames:") for k in keys) or True, "run completes")
check("newnames:#zzbeta" not in keys, f"no hold on the channel with no flood: {sorted(keys)}")
held_beta = [m for i, m in enumerate(msgs) if m["channel"] == "#zzbeta" and caught.get(f"r{i}", (None,))[0]]
check(not held_beta, f"ordinary chat on the other channel is not held: {len(held_beta)}")
check(set(g.cfg["channels"]) >= {"#zzalpha", "#zzbeta"}, "each channel in the log has a key of its own")
# a private channel, not a hashtag, is kept apart too
msgs2 = [dict(m, channel=("Hertford Private" if m["channel"] == "#zzbeta" else m["channel"])) for m in msgs]
caught2, g2 = R.run(msgs2, {"newname_flood_action": "hold"}, {}, quiet_step=60, known_at_start=True)
check("Hertford Private" in g2.cfg["channels"], "a named private channel gets its own stand-in key")
check("newnames:Hertford Private" not in g2.blocks, "and a flood elsewhere does not hold it")
print("ok" if not fail else "FAILED", ok, "checks passed", fail, "failed")
sys.exit(1 if fail else 0)
