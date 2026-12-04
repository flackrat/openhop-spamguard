# The replay tool uses what the log recorded: repeater adverts rebuild the map, the effective text-learning setting
# decides whether your answers teach it, recorded settings and level moves apply in time order (and only when asked),
# and answers that match no message are counted. All names, texts and places are made up.
import json, logging, os, sys, tempfile
from harness import *
logging.disable(logging.WARNING)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import replay
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)

T = 1790000000.0
def msg(i, sender, text, ts, path=("C1", "DE")):
    return {"type": "msg", "ts": ts, "sender": sender, "text": text, "channel": "Public", "path": list(path),
            "packet": f"pk{i}", "_label": None}
msgs = [msg(i, f"Walker {i % 3}", f"Footpath report number {i} from the ridge", T + i * 30) for i in range(12)]
adv = [{"type": "advert", "ts": T + 5, "node": "repeater", "key": "a1b2c3d4", "name": "Ridge Rpt", "lat": 40.1, "lon": -96.2,
        "path": ["C1"]},
       {"type": "advert", "ts": T + 90, "node": "repeater", "key": "e5f6a7b8", "name": "Valley Rpt", "lat": 40.3, "lon": -96.4,
        "path": ["DE"]}]
recs = [{"type": "settings", "ts": T + 1, "why": "started", "version": "6.62.0", "level": 40, "mode": "protect",
         "settings": {"repeat_max": 7, "evidence_log": True, "not_a_setting": 1, "text_sense": False}},
        {"type": "settings", "ts": T + 2000, "why": "moved by Auto level", "version": "6.62.0", "level": 60, "mode": "monitor",
         "settings": {"repeat_max": 9}},
        {"type": "settings", "ts": T + 50, "why": "started", "version": "6.62.0"}]   # only the summary: adds nothing

# --- the log reader keeps adverts and every settings record, oldest first
_fd, p = tempfile.mkstemp(suffix=".jsonl"); os.close(_fd)
with open(p, "w", encoding="utf-8") as f:
    for r in msgs + adv + recs + [{"type": "advert", "ts": T, "node": "repeater", "key": "zz"}]:   # no place: not for the map
        f.write(json.dumps(r) + "\n")
    f.write("not json\n")
a, r = replay.load_extras(p)
check([x["name"] for x in a] == ["Ridge Rpt", "Valley Rpt"], f"adverts with a place, oldest first: {[x.get('name') for x in a]}")
check([x["ts"] for x in r] == [T + 1, T + 50, T + 2000], "every settings record, oldest first")
os.remove(p)

# --- what a record puts in force
s0 = replay.recorded_settings(recs[0])
check(s0.get("repeat_max") == 7 and s0.get("level") == 40, f"a setting and the level are taken: {s0}")
check("evidence_log" not in s0 and "not_a_setting" not in s0 and "mode" not in s0, "files, unknown names and the mode are not")
check(replay.recorded_settings(recs[2]) == {}, "a record with only a summary adds nothing")

# --- adverts reach SpamGuard when given, and not when left out
seen = []
real = sg.SpamGuard.learn_advert
sg.SpamGuard.learn_advert = lambda self, p: (seen.append(p.get("timestamp")), real(self, p))[1]
replay.run([dict(m) for m in msgs], {"level": 50}, {}, quiet_step=60)
none = len(seen); seen.clear()
replay.run([dict(m) for m in msgs], {"level": 50}, {}, quiet_step=60, adverts=adv[:2])
check(none == 0 and len(seen) >= 2, f"the map is rebuilt from the adverts only when they are passed in: {none} then {len(seen)}")
sg.SpamGuard.learn_advert = real

# --- settings follow the log in time order, and the command line wins
late = msgs + [msg(99, "Walker 0", "Footpath report number 99 from the ridge", T + 2100)]
_, g = replay.run([dict(m) for m in late], {}, {}, quiet_step=60, settings_log=sorted(recs, key=lambda x: x["ts"]))
check(g.cfg["level"] == 60 and g.cfg["repeat_max"] == 9, f"the later record is in force at the end: {g.cfg['level']}, {g.cfg['repeat_max']}")
_, g = replay.run([dict(m) for m in msgs], {}, {}, quiet_step=60, settings_log=sorted(recs, key=lambda x: x["ts"]))
check(g.cfg["level"] == 40 and g.cfg["repeat_max"] == 7, f"before the later record only the first applies: {g.cfg['level']}, {g.cfg['repeat_max']}")
check(g.cfg["mode"] == "protect" and not g.cfg["evidence_log"], "a replay stays in protect mode and never writes an evidence log")
_, g = replay.run([dict(m) for m in late], {"repeat_max": 4}, {}, quiet_step=60, settings_log=sorted(recs, key=lambda x: x["ts"]))
check(g.cfg["repeat_max"] == 4, "what you set on the command line is not replaced by a recorded value")
_, g = replay.run([dict(m) for m in msgs], {}, {})
check(g.cfg["level"] == 50, "without the option the recorded settings are ignored, as before")

# --- your answers teach text learning when it is on by default, and not when you turn it off
mark = {"type": "label", "label": "spam", "sender": "Walker 1", "text": msgs[1]["text"], "packet": "pk1", "ts": T + 100}
_, g = replay.run([dict(m) for m in msgs], {"level": 50}, {}, marks=[mark])
check(sg.DEFAULT_CONFIG.get("text_sense") is True and g.labels.get("pk1") == "spam", "on by default, the answer is learnt from")
_, g = replay.run([dict(m) for m in msgs], {"level": 50, "text_sense": False}, {}, marks=[mark])
check(not g.labels, "turned off, it is not")

# --- answers that match no message
labels = {"pk1": "spam", "pk404": "not_spam", "Nobody|never heard": "spam", "pk2": "none"}
check(replay.unmatched_marks(msgs, labels) == 2, f"two answers refer to messages that are not in the log: {replay.unmatched_marks(msgs, labels)}")
# --- several files are combined: the adverts and settings of every file count, in time order
pa, pb = (tempfile.mkstemp(suffix=".jsonl") for _ in range(2))
os.close(pa[0]); os.close(pb[0]); pa, pb = pa[1], pb[1]
for path, rows in ((pa, msgs[:6] + adv[:1] + recs[:1]), (pb, msgs[6:] + adv[1:] + recs[1:2])):
    with open(path, "w", encoding="utf-8") as f:
        for x in rows: f.write(json.dumps(x) + "\n")
M, L, K, A, R = replay.load_all([pb, pa])   # given in the wrong order on purpose
check(len(M) == 12 and [x["name"] for x in A] == ["Ridge Rpt", "Valley Rpt"], f"messages and the adverts of both files are kept: {len(M)}, {[x.get('name') for x in A]}")
check([x["ts"] for x in R] == [T + 1, T + 2000] and [m["ts"] for m in M] == sorted(m["ts"] for m in M), "and settings and messages are in time order")
os.remove(pa); os.remove(pb)
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
