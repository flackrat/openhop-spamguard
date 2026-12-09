# 6.67.0: the airtime breakdown lists up to twelve ways in and says how many there were in all, so the page can show
# the rest as "N other ways in" and open them up. Made-up data.
import os, json, time, logging
from harness import *
logging.disable(logging.WARNING)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
RADIO = {"spreading_factor": 8, "bandwidth": 62500, "coding_rate": 8, "preamble_length": 16}
def pkt(ts, path, ptype, length=60):
    return {"id": os.urandom(6).hex(), "timestamp": ts, "type": ptype, "route": 1, "length": length, "rssi": -100, "snr": 2.0,
            "transmitted": True, "packet_hash": os.urandom(8).hex(), "original_path": json.dumps(path), "payload": ""}
def setup():
    g = guard(mock(), floodguard=True); g.radio = dict(RADIO); g.refresh_openhop_info = lambda *a, **k: None
    g.me = {"name": "Test Rptr", "hash": "5A"}; g.fg.update(ready=time.time() - 86400, learnt_at=time.time()); return g
now = time.time()
for ways in (3, 20):
    g = setup(); ps = []
    for w in range(ways):
        for i in range(3 + (ways - w)):
            ps.append(pkt(now - 1800 + w * 40 + i * 7, ["%02X" % (0x10 + w)], 5, length=70))
    g.ingest(ps)
    b = g.fg_breakdown(now)
    check(b.get("entry_total") == ways, "%d ways in counted as %s" % (ways, b.get("entry_total")))
    check(len(b["entry"]) == min(ways, 12), "listed %d of %d ways in" % (len(b["entry"]), ways))
    check([e["hop"] for e in b["entry"]] == sorted((e["hop"] for e in b["entry"]), key=lambda h: -next(x["airtime_s"] for x in b["entry"] if x["hop"] == h)),
          "busiest first")
print(f"{ok} passed, {fail} failed")
import sys; sys.exit(1 if fail else 0)
