# 6.89.0: unread stretches of packets are never dropped to make room, a stretch that keeps failing is kept until it is too old
# to matter (and the page says so), and a page of packets at one timestamp is reported. Made-up names only.
import sys, logging
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
def fill(m, n, span=3000, same=1):
    for i in range(n):
        m.add(f"Qb{i:05d} Qx", f"Evening all, report {i} from the hill", ["4C", "2F"], ago=span - (i // same) * span / max(1, n // same))
def senders(g): return [e.sender for e in g.events if str(e.sender).startswith("Qb")]
def notes(g): return [str(e.get("msg")) for e in g.activity]
def run(g, polls=60):
    for _ in range(polls):
        g.poll_once()
        if not g.__dict__.get("_gaps"): break
# S1: twenty failed tries in a row do not drop the stretch; it is read when openHop answers again
m = mock(); fill(m, 1600); g = guard(m, floodguard=False, fetch_limit=500)
m.filtered_fail = lambda q: "end_timestamp" in q
for _ in range(25): g.poll_once()
check(g._gaps and g._gaps[0][2] >= 20, "S1 after 25 failures the stretch is still on the list")
check(sum("has not answered" in n for n in notes(g)) == 1, "S1a the page says so, once")
m.filtered_fail = None; run(g)
check(len(set(senders(g))) == 1600 and not g._gaps, f"S1b and everything is read afterwards ({len(set(senders(g)))} of 1600)")
# S2: a full first page on back-to-back polls does not add the same stretch again
m = mock(); fill(m, 3000); g = guard(m, floodguard=False, fetch_limit=500)
m.filtered_fail = lambda q: "end_timestamp" in q
for _ in range(6): g.poll_once()
check(len(g._gaps) == 1, f"S2 one stretch, not one per poll ({len(g._gaps)})")
# S3: more than sixteen separate stretches are joined, none lost
g = guard(mock(), floodguard=False); now = time.time()
for i in range(40): g._add_gap(g._gaps if "_gaps" in g.__dict__ else g.__dict__.setdefault("_gaps", []), now - 6000 + i * 100, now - 6000 + i * 100 + 10)
check(len(g._gaps) <= g.BACKLOG_GAPS, f"S3 at most {g.BACKLOG_GAPS} stretches held ({len(g._gaps)})")
lo = min(x[0] for x in g._gaps); hi = max(x[1] for x in g._gaps)
check(abs(lo - (now - 6000)) < 1e-6 and abs(hi - (now - 6000 + 3910)) < 1e-6, "S3a together they still cover every stretch")
# S4: a stretch older than the long window is let go with a note; a recent one is kept
g = guard(mock(), floodguard=False); now = time.time(); g.__dict__["_gaps"] = []
g._add_gap(g._gaps, now - 20000, now - 19000); g._add_gap(g._gaps, now - 500, now - 100)
g._catch_up([], now - 20000, 500)
check(len(g._gaps) <= 1 and all(x[1] > now - 7200 for x in g._gaps), "S4 only the old stretch is let go")
check(any("older than the reading window" in n for n in notes(g)), "S4a and the page says how long it was")
# S5: a whole page at one timestamp is reported, with no endless loop
m = mock(); now = time.time()
for i in range(700):
    m.packets.append({"id": 700000 + i, "timestamp": now - 100, "type": 5, "payload": enc(f"Qb{i + 50000} Qz", "same instant"), "packet_hash": os.urandom(8).hex(), "original_path": json.dumps(["4C"])})
g = guard(m, floodguard=False, fetch_limit=500)
for _ in range(4): g.poll_once()
check(not g._gaps and any("share one time" in n for n in notes(g)), "S5 a one-timestamp page ends the walk and the page says so")
# S6: traffic faster than recovery keeps the list bounded and loses nothing inside the window
m = mock(); g = guard(m, floodguard=False, fetch_limit=500); k = 0
for r in range(30):
    for i in range(700):
        m.add(f"Qb{k:05d} Qx", f"Report {k} from the hill", ["4C"], ago=2900 - k * 0.1); k += 1
    g.poll_once()
check(len(g._gaps) <= g.BACKLOG_GAPS, f"S6 stretches stay bounded under heavy traffic ({len(g._gaps)})")
run(g, 200)
check(len(set(senders(g))) == k and not g._gaps, f"S6a once traffic stops everything is read ({len(set(senders(g)))} of {k})")
# S7: a long outage of older reads, then recovery
m = mock(); fill(m, 2500); g = guard(m, floodguard=False, fetch_limit=500)
m.filtered_fail = lambda q: "end_timestamp" in q
for _ in range(60): g.poll_once()
m.filtered_fail = None; run(g)
check(len(set(senders(g))) == 2500, f"S7 recovery after a long outage ({len(set(senders(g)))} of 2500)")
# S8: after a restart the whole window is read again, so a stretch waiting at the time is not lost; the page reports waiting and left-out time
m = mock(); fill(m, 2500); g = guard(m, floodguard=False, fetch_limit=500)
m.filtered_fail = lambda q: "end_timestamp" in q
for _ in range(3): g.poll_once()
st = g.health().get("catch_up")
check(st and st["waiting"] >= 1 and st["waiting_s"] > 0, "S8 status shows the stretches waiting")
m.filtered_fail = None; g2 = guard(m, floodguard=False, fetch_limit=500); run(g2)
check(len(set(senders(g2))) == 2500, f"S8a a fresh start reads everything again ({len(set(senders(g2)))} of 2500)")
g = guard(mock(), floodguard=False); g.__dict__["_gaps"] = []; n0 = time.time()
g._add_gap(g._gaps, n0 - 20000, n0 - 19000); g._catch_up([], n0 - 20000, 500)
check(g.health()["catch_up"]["left_out_s"].get("older than the reading window", 0) >= 900, "S8b status adds up the time left out")
print(f"testbacklogsafe689: {ok} ok, {fail} failed"); sys.exit(1 if fail else 0)
