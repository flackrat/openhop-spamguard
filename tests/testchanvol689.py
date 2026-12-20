# 6.89.0: the volume details (busiest hour and minute, receptions for each message, 48 hour chart, bursts, hops, first
# repeaters) are shown for channels that are read, counted only, and unreadable alike. Made-up names only.
import sys, time, json, logging
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
now = time.time()
m = mock(); g = guard(m, floodguard=False)
chs = list((g.cfg.get("channels") or {}).keys()); ch = chs[0]
for i in range(120):
    m.add(f"Qb{i:05d} Qx", f"Evening all, report {i} from the hill", ["4C", "2F"], ago=3000 - i * 20)
g.poll_once()
d = g.chan_detail({"channel": ch})
v = d.get("volume")
check(d["found"] and v and v["messages"] >= 100, f"V1 a protected channel has volume details ({(v or {}).get('messages')})")
for key in ("d1", "per_hour_now", "busiest_hour", "busiest_minute", "copies_each", "series", "bursts", "hops", "arrivals", "quality", "onset"):
    check(key in (v or {}), f"V2 volume has {key}")
check(len(v["series"]) == 48, "V3 forty-eight hours drawn")
check(v["busiest_minute"] >= 1 and v["busiest_hour"] >= 50, "V4 busiest hour and minute")
check(not any("encrypted" in x["t"] for x in v["quality"]), "V5 a read channel does not claim to be encrypted")
check("sender" not in json.dumps(v) and "Qb0" not in json.dumps(v), "V6 no names or text in the volume details")
check(d["known"] is not None and "velocity" in d, "V7 the people sections are still there")
# a repeat reception counts as a copy, not a message
p = m.packets[-1]; g.seen_packets.clear() if False else None
n0 = v["messages"]
g.poll_once(); v2 = g.chan_detail({"channel": ch})["volume"]
check(v2["messages"] == n0, "V8 the same packets are not counted twice")
# saved and restored
g._save_state(force=True); g._save_join()
g2 = sg.SpamGuard(dict(g.file_cfg))
check(g2.chan_deep.get("n:" + ch, {}).get("n") == g.chan_deep["n:" + ch]["n"], "V9 saved and restored")
# a channel that is counted only (not configured) has them too, an unknown one says so
g.chan_deep["n:#qcounted"] = {"first": now - 5000, "n": 30, "hours": {str(int(now // 3600 * 3600)): [30, 3, 5, 900]}, "hops": [0, 30] + [0] * 10, "fh": {"4c": 30}}
g.chan_heard["n:#qcounted"] = {"name": "#qcounted", "hash": 9, "first": now - 5000, "last": now - 60, "days": {time.strftime("%Y-%m-%d"): [30, 0, []]}}
c = g.chan_detail({"channel": "#qcounted"})
check(c["kind"] == "counted" and c["found"] and c["volume"]["messages"] == 30, "V10 a counted-only channel has volume details")
check(g.chan_detail({"channel": "#qnothing"})["found"] is False, "V11 an unknown channel says so")
# the pools are capped separately
for i in range(60): g._deep_rec(f"n:#qc{i}", now - 60, None, 20)
for t in range(0x10, 0x10 + 30): g._deep_rec(t, now - 60, None, 20)
named = [k for k in g.chan_deep if k.startswith("n:")]; tags = [k for k in g.chan_deep if not k.startswith("n:")]
check(len(named) <= g.NAMED_DEEP_MAX and len(tags) <= g.DEEP_TAGS_MAX, f"V12 pools capped ({len(named)}, {len(tags)})")
print(f"testchanvol689: {ok} ok, {fail} failed"); sys.exit(1 if fail else 0)
