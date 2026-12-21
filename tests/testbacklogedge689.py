# 6.89.0 edge cases for the unread-stretch list: merging while recovery runs, expiry at the window edge, a restart halfway,
# a failed page after a merge, and the caps on saved channel details. Made-up names only.
import sys, logging, random, time, json
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
def fill(m, n, span=3000, base_ago=0):
    for i in range(n):
        m.add(f"Qb{i:05d} Qx", f"Evening all, report {i} from the hill", ["4C", "2F"], ago=span - i * span / max(1, n) + base_ago)
def senders(g): return [e.sender for e in g.events if str(e.sender).startswith("Qb")]
def run(g, polls=120):
    for _ in range(polls):
        g.poll_once()
        if not g.__dict__.get("_gaps"): break
# E1: overlapping ranges, a merge at the cap, a good oldest page, a failed page, a new full first page, a restart, then recovery
m = mock(); fill(m, 4000); g = guard(m, floodguard=False, fetch_limit=500)
fails = [0]
def flaky(q):
    if "end_timestamp" in q:
        fails[0] += 1; return fails[0] in (2, 3)
    return False
m.filtered_fail = flaky
for _ in range(4): g.poll_once()
for i in range(700): m.add(f"Qc{i:05d} Qx", f"A newer report {i}", ["4C"], ago=20 - i * 0.02)
for _ in range(3): g.poll_once()
check(len(senders(g)) == len(set(senders(g))), "E1 nothing was processed twice before the restart")
check(len(g._gaps) <= g.BACKLOG_GAPS, "E1a the list stayed within its cap")
m.filtered_fail = None
g2 = guard(m, floodguard=False, fetch_limit=500); run(g2)
got = [e.sender for e in g2.events if str(e.sender)[:2] in ("Qb", "Qc")]
check(len(set(got)) == 4700 and len(got) == len(set(got)), f"E1b after a restart everything in the window is processed once ({len(set(got))} of 4700, {len(got)} events)")
# E2: expiry at the window edge, by the packet time of the stretch
g = guard(mock(), floodguard=False); now = time.time(); w = float(g.cfg.get("long_window_seconds") or 7200)
g.__dict__["_gaps"] = []
g._add_gap(g._gaps, now - w - 400, now - w - 60); g._add_gap(g._gaps, now - w - 30, now - w + 120)
g._catch_up([], now - w - 400, 500)
check(len(g._gaps) == 1 and g._gaps[0][0] >= now - w - 5, f"E2 a stretch ending just before the edge is let go, one ending just after is kept and trimmed ({g._gaps})")
n_notes = [str(e.get("msg")) for e in g.activity if "left out" in str(e.get("msg"))]
check(len(n_notes) == 1, "E2a and one note says so")
# E3: sixteen-stretch cap under a random mix of adds and reads: never over the cap, never an uncovered unread point
rnd = random.Random(7); g = guard(mock(), floodguard=False); gaps = []; g.__dict__["_gaps"] = gaps
pts = set(); bad = 0; maxw = 0.0; sumw = 0.0
for step in range(400):
    if rnd.random() < 0.7 or not gaps:
        lo = rnd.uniform(0, 5000); hi = lo + rnd.uniform(1, 40)
        before = {x for x in range(int(lo) + 1, int(hi))}
        g._add_gap(gaps, lo, hi); pts |= {float(x) for x in before}
        sumw += hi - lo
    else:
        k = rnd.randrange(len(gaps)); lo, hi, _t = gaps.pop(k)
        pts = {x for x in pts if not (lo <= x <= hi)}
    if len(gaps) > g.BACKLOG_GAPS: bad += 1
    if any(not any(a <= x <= b for a, b, _t in gaps) for x in pts): bad += 1
check(bad == 0, f"E3 over 400 random steps the cap and coverage held ({bad} violations)")
# E4: how much wider than the unread time the held ranges get when many are joined
g = guard(mock(), floodguard=False); gaps = []; g.__dict__["_gaps"] = gaps
for i in range(60): g._add_gap(gaps, i * 100.0, i * 100.0 + 10)
cover = sum(b - a for a, b, _t in gaps)
print(f"INFO 60 separate 10 s stretches held as {len(gaps)} ranges covering {cover:.0f} s (unread 600 s)")
check(len(gaps) <= g.BACKLOG_GAPS and cover >= 600, "E4 joined ranges still cover all the unread time")
g = guard(mock(), floodguard=False); gaps = []; g.__dict__["_gaps"] = gaps
for c in range(3):
    for i in range(12): g._add_gap(gaps, c * 5000.0 + i * 20, c * 5000.0 + i * 20 + 5)
print(f"INFO 36 stretches in 3 clusters held as {len(gaps)} ranges covering {sum(b - a for a, b, _t in gaps):.0f} s")
check(sum(b - a for a, b, _t in gaps) < 3 * 12 * 20 + 1, "E4a clustered stretches are joined within their cluster, so little already-read time is added")
# E5: saved channel details stay inside their caps through a restart, eviction and reappearance
g = guard(mock(), floodguard=False); now = time.time()
for i in range(70): g._deep_rec(f"n:#qchan{i:02d}", now - 60, None, 20)
for i in range(70): g._deep_rec(f"n:#qchan{i:02d}", now - 50, None, 20)
g._save_state(force=True); g._save_join()
g3 = sg.SpamGuard(dict(g.file_cfg))
named = [k for k in g3.chan_deep if k.startswith("n:")]
check(0 < len(named) <= g3.NAMED_DEEP_MAX, f"E5 after a restart at most {g3.NAMED_DEEP_MAX} named channels ({len(named)})")
st = read_state(g.cfg["state_file"]); st["chan_deep"] = {f"n:#qx{i}": {"first": now, "n": 1, "hours": {}, "hops": [0] * 12, "fh": {}} for i in range(200)}
g3._apply_state(st)
check(len([k for k in g3.chan_deep if k.startswith("n:")]) <= g3.NAMED_DEEP_MAX, "E5a an oversized saved file is cut to the cap on loading")
g._deep_rec("n:#qlate", now - 5, None, 20)
check("n:#qlate" in g.chan_deep or len([k for k in g.chan_deep if k.startswith("n:")]) == g.NAMED_DEEP_MAX, "E5b a channel that reappears is followed again when there is room")
# E6: two channels sharing a one-byte tag say so
g = guard(mock(), floodguard=False); now = time.time()
g._vol_names = {"4c": {"n:#qone", "n:#qtwo"}}
for k in ("n:#qone",):
    g._deep_rec(k, now - 60, None, 20)
g.chan_heard["n:#qone"] = {"name": "#qone", "hash": 0x4c, "first": now - 100, "last": now - 10, "days": {time.strftime("%Y-%m-%d"): [1, 0, []]}}
d = g._detail_deep(now, "n:#qone", g.chan_deep["n:#qone"], g.chan_heard["n:#qone"], {"now": round(now)}, False)
check(any("shares its one-byte tag" in x["t"] for x in d["quality"]), "E6 a shared tag is stated as a limit, not hidden")
# E7: packets sharing the newest timestamp are not lost at the recovery boundary
m = mock(); now = time.time(); T = now - 100
for i in range(5): m.packets.append({"id": 100 + i, "timestamp": T - 50 + i, "type": 5, "payload": enc(f"Qd{i:05d} Qx", "before"), "packet_hash": os.urandom(8).hex(), "original_path": json.dumps(["4C"])})
m.packets.append({"id": 200, "timestamp": T, "type": 5, "payload": enc("Qd90000 Qx", "newest so far"), "packet_hash": os.urandom(8).hex(), "original_path": json.dumps(["4C"])})
g = guard(m, floodguard=False, fetch_limit=500); g.poll_once()
for i in range(300): m.packets.append({"id": 1000 + i, "timestamp": T, "type": 5, "payload": enc(f"Qe{i:05d} Qx", f"same instant {i}"), "packet_hash": os.urandom(8).hex(), "original_path": json.dumps(["4C"])})
for i in range(300): m.packets.append({"id": 2000 + i, "timestamp": T + 1, "type": 5, "payload": enc(f"Qf{i:05d} Qx", f"next instant {i}"), "packet_hash": os.urandom(8).hex(), "original_path": json.dumps(["4C"])})
run(g, 20)
n_e = len({e.sender for e in g.events if str(e.sender)[:2] in ("Qe", "Qf")})
check(n_e == 600, f"E7 packets sharing the newest timestamp are all read when they fit in a page ({n_e} of 600)")
# E8: a merged stretch straddling the window edge keeps its newer part
g = guard(mock(), floodguard=False); now = time.time(); w = float(g.cfg.get("long_window_seconds") or 7200); g.__dict__["_gaps"] = []
g._add_gap(g._gaps, now - w - 300, now - w - 100); g._add_gap(g._gaps, now - w - 120, now - w + 500)
g._catch_up([], now - w - 300, 500)
check(len(g._gaps) == 1 and abs(g._gaps[0][1] - (now - w + 500)) < 1e-6 and g._gaps[0][0] >= now - w - 5, f"E8 only the old part of a joined stretch is let go ({g._gaps})")
# E9: equal distances are joined the same way every time
def build():
    g = guard(mock(), floodguard=False); gp = []; g.__dict__["_gaps"] = gp
    for i in range(30): g._add_gap(gp, i * 100.0, i * 100.0 + 10)
    return [(a, b) for a, b, _t in gp]
a1, a2, a3 = build(), build(), build()
check(a1 == a2 == a3 and len(a1) == 16, "E9 equal distances give the same result each time")
print(f"testbacklogedge689: {ok} ok, {fail} failed"); sys.exit(1 if fail else 0)
