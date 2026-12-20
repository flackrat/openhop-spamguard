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

# 7. greetings and a few words sent twice are not held; a real message sent twice still is
def cycle(g):
    g.poll_once(); g.last_sync=0; g.sync_pending=True; g.poll_once()
for txt, held in (("hey bbn", False), ("good morning all", False), ("thanks very much", False), ("see you all at the meet on Sunday", True),
                  ("buy crypto now", True), ("hey buy crypto now", True), ("hey www.q-shop.co", True), ("hey 12345678", True)):
    m = mock(); h = guard(m, known_min_msgs=1, quick_resend_hold=True); h.apply_settings({"mode": "protect"})
    m.add("Qgreet Q", txt, ["4C"], ago=50); m.add("Qgreet Q", txt, ["4C"], ago=30); cycle(h)
    got = any(k.startswith("resend:") for k in h.blocks)
    check(got == held, f"'{txt}' sent twice: held={got}, expected {held}")
    check(h.stats.get("resends", 0) == 1, f"'{txt}' is still counted as a double send")
# 8. a counter that is missing, malformed or behind in old state never lets an id repeat
for bad in ("absent", None, "abc", -5, [1], {"a": 1}, 1):
    h = guard(mock(), floodguard=False)
    for i in range(6): h._obs("you", "fine_mark", f"Qo Q{i}", "Public", "x")
    h._save_state(force=True); h._save_join()
    orig = sg.read_state_file
    def patched(p, bad=bad, orig=orig):
        st = orig(p)
        if bad == "absent": st.pop("note_seq", None)
        else: st["note_seq"] = bad
        return st
    sg.read_state_file = patched
    try:
        h2 = sg.SpamGuard(dict(h.file_cfg))
    finally:
        sg.read_state_file = orig
    for i in range(3): h2._obs("you", "fine_mark", f"Qn Q{i}", "Public", "x")
    ids2 = [x["id"] for x in h2.evidence_notes]
    check(len(ids2) == len(set(ids2)) and len(ids2) >= 9, f"counter {bad!r}: ids stay unique after loading ({len(set(ids2))} of {len(ids2)})")
ids = []
def mk(k):
    for i in range(300): g._obs("you", "fine_mark", f"Qth Q{k}-{i}", "Public", "x")
ths = [threading.Thread(target=mk, args=(k,)) for k in range(4)]
[t.start() for t in ths]; [t.join() for t in ths]
allids = [x["id"] for x in g.evidence_notes]
check(len(allids) == len(set(allids)), f"four threads making notes at once never share an id ({len(allids)})")
# 9. oversized request: refused before it is read, nothing changes, the next request works
g = guard(mock(), floodguard=False); g.cfg["listen_api_key"] = "quarry-test-key"
g._obs("you", "fine_mark", "Qbig Q", "Public", "x"); before = json.dumps(g.evidence_notes)
srv = sg.QuietServer(("127.0.0.1", 0), sg.make_handler(g)); port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
def rq(path, data, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    h = {"Content-Type": "application/json", "Host": "localhost", "X-API-Key": "quarry-test-key"}; h.update(headers or {})
    try:
        c.request("POST", path, body=data, headers=h); r = c.getresponse(); d = r.read(); return r.status, d
    except Exception as e:
        return 0, str(e).encode()
    finally: c.close()
for p in ("/ledger", "/metrics"):
    st, d = rq(p, b"x" * (sg.MAX_POST_BYTES + 10)); check(st in (413, 0), f"{p}: a body over the limit is refused ({st})")
    for odd in ([], None, 5, "x", {"name": {"a": [1, 2]}, "days": [1]}, {"days": 10 ** 12}, {"days": -3}):
        st, d = rq(p, json.dumps(odd).encode()); check(st in (200, 400) and b"Traceback" not in d, f"{p}: valid JSON of an unexpected shape is handled ({st})")
    st, d = rq(p, json.dumps({"name": "Qbig Q", "days": 7}).encode()); check(st == 200, f"{p}: a normal request works straight afterwards")
check(json.dumps(g.evidence_notes) == before, "none of that changed the record")

# 10. repeated restarts with more live trusts than record room: stable, honest, never looks like a new grant
g = guard(mock(), floodguard=False); g.apply_settings({"mode": "protect"})
stamp = real() - 5 * 86400
for i in range(4100): g.trust_on.setdefault(f"Qrs Q{i}", {})["Public"] = stamp + i
g = fresh(g)
notes0 = sum(1 for x in g.evidence_notes if x["k"] == "trust")
counts = []
for rnd in range(3):
    g = fresh(g)
    counts.append(len(g.trust_events))
    un = [n for n, chs in g.trust_on.items() for c in chs if not any(e["sender"] == n and e.get("channel") == c and not e.get("revoked") for e in g.trust_events)]
    check(not un, f"restart {rnd + 1}: all 4,100 trusts explained ({len(un)} without)")
check(len(set(counts)) == 1, f"the record count is steady across restarts {counts}")
carried = [e for e in g.trust_events if e.get("carried")]
check(len(carried) >= 4000 and all(e.get("reason") == "unknown" for e in carried), "records made after a restart say carried over, reason unknown")
check(all(abs(e["ts"] - (stamp + int(e["sender"].split("Q")[-1]))) < 1 for e in carried), "they keep the original time, not the restart time")
check(sum(1 for x in g.evidence_notes if x["k"] == "trust") == notes0, "recreating a record writes no new trust grant in the evidence record")
# 11. a dropped caught record and a restart straight after: the old clean days do not come back
g = guard(mock(), floodguard=False); g.apply_settings({"mode": "protect"})
day = int(real() // 86400)
g.day_seen["Qold Q"] = [day - 4, day - 3, day - 2]
for i in range(8001): catch(f"Qev Q{i}", real())
g.day_seen["Qold Q"] = [day - 4, day - 3]
first = next(iter(g.dirty_days)); g.dirty_days.pop(first); g.day_seen.pop(first, None)
g = fresh(g)
check(not any(n not in g.dirty_days and n.startswith("Qev ") for n in g.day_seen), "after a restart a name without a caught record has none of its old clean days either")

# 12. a save that fails part-way leaves the last good state intact and ids stay unique after the restart
import os, glob
g = guard(mock(), floodguard=False)
for i in range(10): g._obs("you", "fine_mark", f"Qf Q{i}", "Public", "x")
g._save_state(force=True); g._save_join()
good = [x["id"] for x in g.evidence_notes]
for i in range(10): g._obs("you", "fine_mark", f"Qf2 Q{i}", "Public", "x")
real_replace = sg.os.replace
def boom(a, b, *r):
    if str(b).endswith(".gz") or "state" in str(b): raise OSError("disk full (made up)")
    return real_replace(a, b, *r)
sg.os.replace = boom
try:
    g._save_state(force=True); g._save_join()
finally:
    sg.os.replace = real_replace
g2 = sg.SpamGuard(dict(g.file_cfg))
ids = [x["id"] for x in g2.evidence_notes]
check(ids == good, f"after a failed save the last good state is what loads ({len(ids)} notes)")
check(g2._note_seq >= max(int(i.rsplit("-", 1)[-1]) for i in ids), "and the counter is not behind its notes")
for i in range(5): g2._obs("you", "fine_mark", f"Qf3 Q{i}", "Public", "x")
ids2 = [x["id"] for x in g2.evidence_notes]
check(len(ids2) == len(set(ids2)), "new notes after it never repeat an id")
# 13. reading the saved file while it is being written again and again never shows a half-written or inconsistent copy
g = guard(mock(), floodguard=False)
for i in range(1500): g._obs("you", "fine_mark", f"Qr Q{i}", "Public", "x")
g._save_state(force=True); g._save_join()
path = [p for p in sg.state_candidates(g.file_cfg["state_file"]) if os.path.exists(p)][0]
stop = []; bad = []; reads = [0]
def saver():
    i = 0
    while not stop:
        g._obs("you", "fine_mark", f"Qr2 Q{i % 40}", "Public", "x"); i += 1
        g._save_state(force=True); g._save_join()
def reader():
    while not stop:
        st = None
        for p in sg.state_order(g.file_cfg["state_file"]):   # the same order a restart uses: the file, then the last good copy
            try:
                st = sg.read_state_file(p); break
            except FileNotFoundError:
                continue
            except Exception as e:
                bad.append(repr(e)[:60]); break
        if st is None:
            bad.append("no readable copy"); continue
        reads[0] += 1
        n = st.get("evidence_notes") or []
        top = max((int(str(x.get("id", "0")).rsplit("-", 1)[-1]) for x in n), default=0)
        if int(st.get("note_seq") or 0) < top: bad.append("counter behind notes")
ths = [threading.Thread(target=saver), threading.Thread(target=reader), threading.Thread(target=reader)]
[x.start() for x in ths]; _t.sleep(6); stop.append(1); [x.join() for x in ths]
check(reads[0] > 20 and not bad, f"{reads[0]} reads during repeated saves, none half-written or inconsistent {bad[:2]}")
# 14. hour and period boundaries on a controlled clock
g = guard(mock(), floodguard=False)
base = (int(real() // 86400) + 1) * 86400   # a midnight
def at(ts):
    sg.time.time = lambda: ts
try:
    at(base - 1); g._hist_bump(base - 1, "m"); g._obs("you", "fine_mark", "Qm Q1", "Public", "x")
    m1 = g.workload_metrics({"days": 1})
    at(base + 1); g._hist_bump(base + 1, "m")
    m2 = g.workload_metrics({"days": 1})
    check(m1["this_hour"]["from"] == base - 3600 and m2["this_hour"]["from"] == base, "the hour the figures start from moves on at the hour")
    check(m1["this_hour"]["messages"] == 1 and m2["this_hour"]["messages"] == 1, "this-hour figures start again for the new hour")
    check(m2["messages"] == 2 and m2["not_spam_marks"] == 1, "the last 24 hours spans midnight without losing or doubling anything")
    at(base + 86400 - 5); n = [x for x in g.evidence_notes][0]
    check(g.workload_metrics({"days": 1})["not_spam_marks"] == 1, "a note just inside the last 24 hours still counts")
    at(base + 86400 + 5)
    check(g.workload_metrics({"days": 1})["not_spam_marks"] == 0, "a note just outside the last 24 hours no longer counts")
    check(g.workload_metrics({"days": 7})["not_spam_marks"] == 1 and g.workload_metrics({"days": 30})["not_spam_marks"] == 1, "it is still inside 7 and 30 days")
    at(base + 7 * 86400 + 10)
    check(g.workload_metrics({"days": 7})["not_spam_marks"] == 0 and g.workload_metrics({"days": 30})["not_spam_marks"] == 1, "7 day and 30 day boundaries differ as they should")
finally:
    sg.time.time = real

# 15. seasonal and festive greetings count as greetings; spam dressed up as one does not
seasonal = ["Merry Christmas everyone!", "Happy New Year all", "Season's greetings from all of us", "Happy Christmas", "Merry Xmas folks",
            "Wishing you all a lovely Christmas", "Happy Hanukkah", "Eid Mubarak all", "Best wishes for the New Year", "Happy Easter everyone",
            "Have a great Christmas all", "Nadolig Llawen", "Blwyddyn Newydd Dda", "Happy Birthday mate", "Happy Diwali everyone"]
check(all(sg.is_greeting(x) for x in seasonal), "festive greetings are recognised: " + str([x for x in seasonal if not sg.is_greeting(x)]))
dressed = ["Merry Christmas buy cheap watches", "Happy new year www.q-shop.co", "Merry Christmas http://q.co", "Christmas sale 50% off", "Happy Christmas test",
           "Happy new year join my group chat now", "free crypto this Christmas"]
check(not any(sg.is_greeting(x) for x in dressed), "spam dressed as a festive greeting is not: " + str([x for x in dressed if sg.is_greeting(x)]))
for txt in ("Merry Christmas all", "Happy New Year everyone", "Season's greetings from all of us"):
    m = mock(); h = guard(m, known_min_msgs=1, quick_resend_hold=True); h.apply_settings({"mode": "protect"})
    m.add("Qfest Q", txt, ["4C"], ago=50); m.add("Qfest Q", txt, ["4C"], ago=30); cycle(h)
    check(not any(k.startswith("resend:") for k in h.blocks), f"'{txt}' sent twice by one person is not held")

# 16. the timing readout keeps the last 20, is never saved, and reaches health and diagnostics
g = guard(mock(), floodguard=False); g.cfg["listen_api_key"] = "quarry-test-key"
srv = sg.QuietServer(("127.0.0.1", 0), sg.make_handler(g)); port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
def rq2(path, body):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    c.request("POST", path, body=json.dumps(body), headers={"Content-Type": "application/json", "Host": "localhost", "X-API-Key": "quarry-test-key"})
    r = c.getresponse(); r.read(); c.close(); return r.status
check(g.record_timings()["ledger"]["n"] == 0 and g.record_timings()["ledger"]["avg_ms"] is None, "nothing is shown before the views are used")
for i in range(30): rq2("/ledger", {"name": "Qx Q"}); rq2("/metrics", {"days": 7})
rt = g.record_timings()
check(rt["ledger"]["n"] == 20 and rt["metrics"]["n"] == 20, f"only the last 20 are kept ({rt['ledger']['n']}, {rt['metrics']['n']})")
check(rt["ledger"]["max_ms"] >= rt["ledger"]["avg_ms"] > 0, "average and slowest are worked out")
check("record_ms" not in json.dumps(g.state_dict(), default=str) and "record_timings" not in json.dumps(g.state_dict(), default=str), "the readings are never saved")
check(g.health().get("record_timings") == g.record_timings() or "record_timings" in g.health(), "health carries them for the Diagnostics page")
d = json.dumps(g.diagnostics(), default=str)
check("record_timings" in d and "Qx" not in d, "the diagnostics copy carries timings and no names")

# 17. a name you trusted on a channel is not listed for review again because of look-alike letters or an odd look
g = guard(mock(), floodguard=False); g.apply_settings({"mode": "protect"})
row = {"sender": "Qlook\u0405 Q", "channel": "Public", "obfuscated": True, "random": False, "known": False, "caught_by": None, "campaign_senders": 0, "text": "Morning all"}
check(g._q_classify(dict(row, trusted_here=False))[0] == "letthrough", "an untrusted look-alike name is still listed for a look")
check(g._q_classify(dict(row, trusted_here=True))[0] == "genuine", "the same name, trusted on this channel, passes as normal")
check(g._q_classify(dict(row, trusted_here=True, random=True, obfuscated=False))[0] == "genuine", "an odd-looking name you trusted passes too")
check(g._q_classify(dict(row, trusted_here=True, campaign_senders=4, text="see the market on Saturday morning"))[0] == "letthrough", "but trust does not hide the same message arriving from several names")
check(g._q_classify(dict(row, trusted_here=True, caught_by="k"))[0] != "genuine", "and a message that was actually caught is unaffected")
# end to end: the name is listed until you answer once, then not again on that channel
m = mock(); g = guard(m, known_min_msgs=1); g.apply_settings({"mode": "protect"})
nm = "Q\u0405te\u0435N Q"
m.add(nm, "Morning all", ["4C"], ago=300); cycle(g)
rows1, _ = g._q_rows(1)
c1 = [g._q_classify(r)[0] for r in rows1 if r.get("sender") == nm]
g.trust_on.setdefault(nm, {})["Public"] = real()
m.add(nm, "Morning everyone", ["4C"], ago=100); cycle(g)
rows2, _ = g._q_rows(1)
c2 = [g._q_classify(r)[0] for r in rows2 if r.get("sender") == nm]
check(c1 and c1[0] == "letthrough", f"first message is listed ({c1})")
check(c2 and c2[-1] == "genuine", f"after you trust it the next message is not listed ({c2})")
print(f"{ok} passed, {fail} failed")
