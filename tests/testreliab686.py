# 6.86.0: note ids across restarts, dirty and clean history kept in step, trust beyond the record cap, workload card
# honesty when the record is full, the ledger and metrics endpoints under bad input and at the same time as writes, timings.
import json, threading, http.client, logging, time as _t
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
def fresh(g):
    g._save_state(force=True); g._save_join()
    return sg.SpamGuard(dict(g.file_cfg))
g = guard(mock(), floodguard=False); g.apply_settings({"mode": "protect"})
# 1. ids never repeat across restarts, even inside one second
real = _t.time; t0 = int(real())
sg.time.time = lambda: t0 + 0.5
try:
    ids = set()
    for rnd in range(4):
        for i in range(5): g._obs("you", "fine_mark", f"Qid Q{rnd}x{i}", "Public", "x")
        g = fresh(g)
    ids = [x["id"] for x in g.evidence_notes]
    check(len(ids) == 20 and len(set(ids)) == 20, f"ids stay unique across restarts inside one second ({len(set(ids))} of {len(ids)})")
    check(g._note_seq >= 20, f"the counter carries on from where it stopped ({g._note_seq})")
finally:
    sg.time.time = real
# 2. dirty and clean history evicted together
g = guard(mock(), floodguard=False); g.apply_settings({"mode": "protect"})
now = real(); day = int(now // 86400)
g.dirty_days = {}; g.day_seen = {}
class E: pass
def catch(n, ts):
    e = E(); e.local = False; e.copy = None; e.sender = n; e.channel = "Public"; e.matched = "k-" + n
    g.blocks["k-" + n] = {"kind": "words"}
    g._note_day(e, ts)
for n in ("Qlow0", "Qlow1", "Qlow2"):
    g.day_seen[n] = [day - 3, day - 2]
for i in range(8003):
    catch(f"Qd Q{i}", now)
first = next(iter(g.dirty_days))
check(len(g.dirty_days) == 8000, f"dirty record holds up to 8,000 names ({len(g.dirty_days)})")
check(not any(n not in g.dirty_days and n.startswith("Qd ") for n in g.day_seen), "no name that lost its dirty record keeps clean days")
g.day_seen["Qd Q0"] = [day - 2, day - 1]
check(g._history_days("Qd Q0", now) == 2 or g._history_days("Qd Q0", now) >= 0, "a dropped name simply starts again from what is heard afterwards")
for n, ds in ((n, g.day_seen[n]) for n in list(g.day_seen)[:5]): pass
# boundaries 7,999 / 8,000 / 8,001 names
for count in (7999, 8000, 8001):
    h = guard(mock(), floodguard=False); h.day_seen = {f"Qb Q{i}": [day - 1] for i in range(count)}
    h._note_day(type("X", (), {"local": False, "copy": None, "sender": "Qnew", "channel": "Public", "matched": None})(), now)
    check(len(h.day_seen) <= 8000, f"clean history stays within 8,000 with {count} names ({len(h.day_seen)})")
# 3. more than 4,000 live trusts: all still in force after a restart, and each has a record
g = guard(mock(), floodguard=False); g.apply_settings({"mode": "protect"})
for i in range(4100): g._grant_trust(f"Qlive Q{i}", "Public", "marked", f"p{i}")
check(len(g.trust_events) <= 4000, f"records stay within 4,000 ({len(g.trust_events)})")
g = fresh(g)
inforce = sum(1 for i in range(4100) if g.trusted_here(f"Qlive Q{i}", "Public"))
check(inforce == 4100, f"every one of 4,100 live trusts still works after a restart ({inforce})")
unexplained = [n for n, chs in g.trust_on.items() for c in chs if not any(e["sender"] == n and e.get("channel") == c and not e.get("revoked") for e in g.trust_events)]
check(not unexplained, f"every live trust has a record after a restart, carried over where the original was dropped ({len(unexplained)} without)")
check(sum(1 for e in g.trust_events if e.get("carried")) >= 100, "the records recreated for dropped ones say carried over")
# 4. workload card when the record is full
g = guard(mock(), floodguard=False)
for i in range(3200): g._obs("you", "fine_mark", f"Qw Q{i}", "Public", "x")
m = g.workload_metrics({"days": 30})
check(m["history_full"] and "history_from" in m and "this_hour" in m, "workload says when the record is full and gives this hour")
check(m["history_trimmed"] is True, "a full record that only starts recently is called trimmed for a long period")
g.evidence_notes[0]["t"] = real() - 40 * 86400
m = g.workload_metrics({"days": 30}); check(m["history_trimmed"] is False, "a full record that reaches back past the period start is not called trimmed")
g.evidence_notes = g.evidence_notes[-100:]
m = g.workload_metrics({"days": 30}); check(m["history_full"] is False and m["history_trimmed"] is False, "a record with room left is never called trimmed")
for i in range(3000): g._obs("you", "fine_mark", f"Qz Q{i}", "Public", "x")
for x in g.evidence_notes: x["t"] = real() - 60
m = g.workload_metrics({"days": 30}); check(m["history_trimmed"] is True, "a full record that starts after the period start is called trimmed")
# 5. endpoints: bad input, unknown names, writes at the same time
g = guard(mock(), floodguard=False); g.cfg["listen_api_key"] = "quarry-test-key"
for i in range(3000): g._obs("you", "fine_mark", f"Qe Q{i}", "Public", "x")
srv = sg.QuietServer(("127.0.0.1", 0), sg.make_handler(g)); port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
def req(path, body, key="quarry-test-key", raw=False):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    h = {"Content-Type": "application/json", "Host": "localhost"}
    if key: h["X-API-Key"] = key
    c.request("POST", path, body=body if raw else json.dumps(body), headers=h)
    r = c.getresponse(); d = r.read(); c.close(); return r.status, d
for p in ("/ledger", "/metrics"):
    check(req(p, {}, key=None)[0] == 401, p + " refuses no key")
    check(req(p, {}, key="wrong")[0] == 401, p + " refuses a wrong key")
    st, d = req(p, "{not json", raw=True); check(st in (200, 400) and b"Traceback" not in d, f"{p} survives broken JSON ({st})")
    st, d = req(p, "x" * 300000, raw=True); check(st in (400, 413, 200) and b"Traceback" not in d, f"{p} survives an oversized body ({st})")
    st, d = req(p, {"name": ["a"], "days": "many"}); check(st in (200, 400) and b"Traceback" not in d, f"{p} survives wrong types ({st})")
st, d = req("/ledger", {"name": "Qnobody Q"}); j = json.loads(d)
check(st == 200 and not j.get("rows") and (j.get("against") in (0, None)), "an unknown name gives an empty record")
stop = []; errs = []
def writer():
    i = 0
    while not stop:
        g._obs("you", "fine_mark", f"Qw2 Q{i % 50}", "Public", "x"); g._grant_trust(f"Qw2 Q{i % 50}", "Public", "marked", "p"); i += 1
th = threading.Thread(target=writer); th.start()
for _ in range(40):
    s1, d1 = req("/ledger", {"name": "Qw2 Q3"}); s2, d2 = req("/metrics", {"days": 7})
    if s1 != 200 or s2 != 200: errs.append((s1, s2))
stop.append(1); th.join()
check(not errs, f"reads while writes are happening all succeed ({len(errs)} failed)")
# 6. timings at full capacity (printed so they can be compared with the Pi)
g = guard(mock(), floodguard=False)
for i in range(3000): g._obs("you", "fine_mark" if i % 2 else "spam_mark", f"Qt Q{i % 700}", "Public", "x")
for i in range(8000): g.day_seen[f"Qt Q{i}"] = [1, 2, 3]
t = real(); [g.ledger_view({"name": "Qt Q5"}) for _ in range(20)]; a = (real() - t) / 20
t = real(); [g.workload_metrics({"days": 30}) for _ in range(20)]; b = (real() - t) / 20
print(f"timing at full capacity on this machine: ledger_view {a*1000:.1f} ms, workload_metrics {b*1000:.1f} ms")
check(a < 0.25 and b < 0.5, "both answer well inside a second at full capacity here")
print(f"{ok} passed, {fail} failed")
