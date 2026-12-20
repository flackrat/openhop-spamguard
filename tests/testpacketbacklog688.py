# 6.88.0: a backlog of more than one page of packets (after downtime, a restart or a burst) is read in full, a few
# pages per poll, and nothing is skipped or read twice. Made-up names only.
import sys, logging
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
def fill(m, n, span=3000, same=1, other=0):
    """n channel messages from n different made-up names over `span` seconds; `same` packets share a timestamp."""
    now = time.time()
    for i in range(n):
        m.add(f"Qb{i:05d} Qx", f"Evening all, report {i} from the hill", ["4C", "2F"], ago=span - (i // same) * span / max(1, n // same))
    for i in range(other):
        m.packets.append({"id": 900000 + i, "timestamp": now - 10 - i * 3, "type": 2, "payload": "", "packet_hash": os.urandom(8).hex(), "original_path": "[]"})
def counting(g):
    """Count the packet reads (not adverts, not other calls) a guard makes."""
    c = [0]; orig = g._api
    def api(method, path, *a, **k):
        if "/api/filtered_packets" in path and "type=" not in path: c[0] += 1
        return orig(method, path, *a, **k)
    g._api = api; return c
def senders(g): return [e.sender for e in g.events if str(e.sender).startswith("Qb")]
def run(g, polls=40):
    n = 0
    while n < polls:
        g.poll_once(); n += 1
        if not g.__dict__.get("_gaps"): break
    return n
for N in (499, 500, 501, 1000, 1501, 4000):
    m = mock(); fill(m, N); g = guard(m, floodguard=False, fetch_limit=500)
    cc = counting(g); n = run(g)
    got = senders(g)
    check(len(got) == N and len(set(got)) == N, f"B1 {N} packets: all processed once ({len(set(got))} of {N}, {len(got)} events)")
    check(not g._gaps, f"B2 {N}: nothing left unread")
    if N < 500: check(cc[0] == 1, f"B3 {N}: one read ({cc[0]})")
# several packets share a timestamp, across page edges
m = mock(); fill(m, 1300, same=7); g = guard(m, floodguard=False, fetch_limit=500); run(g)
check(len(set(senders(g))) == 1300, f"B4 identical timestamps across page edges: {len(set(senders(g)))} of 1300")
m = mock(); fill(m, 1100, same=50); g = guard(m, floodguard=False, fetch_limit=500); run(g)
check(len(set(senders(g))) == 1100, f"B4a fifty to a timestamp: {len(set(senders(g)))} of 1100")
# mixed packet types take rows from the page but cost no messages
m = mock(); fill(m, 900, other=700); g = guard(m, floodguard=False, fetch_limit=500); run(g)
check(len(set(senders(g))) == 900, f"B5 mixed packet types: {len(set(senders(g)))} of 900")
# bounded work per poll
m = mock(); fill(m, 4000); g = guard(m, floodguard=False, fetch_limit=500); cc = counting(g); g.poll_once()
check(cc[0] <= 1 + g.BACKLOG_PAGES, f"B6 one poll makes at most {1 + g.BACKLOG_PAGES} requests ({cc[0]})")
check(g._gaps and len(senders(g)) <= 500 * (1 + g.BACKLOG_PAGES), "B6a and the rest waits its turn")
# a restart in the middle of recovery: a new copy reads the window again and gets everything
g2 = guard(m, floodguard=False, fetch_limit=500); run(g2)
check(len(set(senders(g2))) == 4000, f"B7 a restart partway: {len(set(senders(g2)))} of 4000")
# older pages failing, then working: nothing skipped, the unread stretch is kept
m = mock(); fill(m, 1600); g = guard(m, floodguard=False, fetch_limit=500)
cnt = [0]
def failing(q):
    if "end_timestamp" in q:
        cnt[0] += 1; return cnt[0] <= 4
    return False
m.filtered_fail = failing
g.poll_once(); g.poll_once()
check(g._gaps and len(set(senders(g))) < 1600, "B8 while older pages fail the stretch stays on the list")
run(g)
check(len(set(senders(g))) == 1600 and not g._gaps, f"B8a after they work again everything is read ({len(set(senders(g)))} of 1600)")
m.filtered_fail = lambda q: "end_timestamp" in q
g = guard(m, floodguard=False, fetch_limit=500); g.poll_once(); g.poll_once()
check(g.last_error is None and g._gaps, "B9 failing older pages never fail the poll")
# an empty older page is treated as a failure, not as 'finished'
m = mock(); fill(m, 900); g = guard(m, floodguard=False, fetch_limit=500)
m.filtered_fail = None
orig = g._api
def empty_older(method, path, *a, **k):
    if "end_timestamp" in path: return {"success": True, "data": []}
    return orig(method, path, *a, **k)
g._api = empty_older; g.poll_once()
check(g._gaps and g._gaps[0][2] >= 1, "B10 an empty older page counts as a failed try")
g._api = orig; run(g)
check(len(set(senders(g))) == 900, f"B10a and is retried ({len(set(senders(g)))} of 900)")
# new packets while catching up, one exactly on the edge of the unread stretch
m = mock(); fill(m, 2000); g = guard(m, floodguard=False, fetch_limit=500); g.poll_once()
edge = g._gaps[0][1]
m.packets.append({"id": 800001, "timestamp": edge, "type": 5, "payload": enc("Qb99991 Qx", "On the edge of the gap"), "packet_hash": os.urandom(8).hex(), "original_path": json.dumps(["4C"])})
for i in range(30): m.add(f"Qb9{i:04d} Qn", f"A newer one {i}", ["4C"], ago=1 + i * 0.01)
run(g)
got = set(senders(g))
check(len(got) == 2000 + 30 + 1, f"B11 new packets and one on the edge during catch-up: {len(got)} of 2031")
# a full page at one timestamp cannot be read past; it must not loop
m = mock(); now = time.time()
for i in range(700):
    m.packets.append({"id": 700000 + i, "timestamp": now - 100, "type": 5, "payload": enc(f"Qb{i + 50000} Qz", "same instant"), "packet_hash": os.urandom(8).hex(), "original_path": json.dumps(["4C"])})
g = guard(m, floodguard=False, fetch_limit=500); cc = counting(g); g.poll_once(); g.poll_once(); g.poll_once()
check(cc[0] <= 3 * (1 + g.BACKLOG_PAGES) and not g._gaps, "B12 a page all at one timestamp ends the walk, no endless loop")
# steady state: a short page is one request and keeps no list
m = mock(); fill(m, 40); g = guard(m, floodguard=False, fetch_limit=500); g.poll_once(); cc = counting(g); g.poll_once()
check(cc[0] == 1 and not g._gaps, "B13 an ordinary poll is still one request")
check(g.last_packet_ts is not None and abs(g.last_packet_ts - max(p["timestamp"] for p in m.packets)) < 1, "B14 the reading point follows the newest packet")
print("testpacketbacklog688: %d ok, %d failed" % (ok, fail)); sys.exit(1 if fail else 0)
