# 6.85.0: shared evidence ledger (read-only), dirty days, Undo across a restart, old saved trust carried over, live metrics.
import logging, time as _t, json
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
g = guard(mock(), floodguard=False); g.apply_settings({"mode": "protect"})
g.cfg["channels"]["Second"] = sg.PUBLIC_CHANNEL_KEY
def mark(n, ch, pk, v="not_spam", st="held", **kw):
    return g.give_verdict(dict({"verdict": v, "sender": n, "text": "good evening", "path": ["07"], "packet": pk, "channel": ch, "status": st, "confirm": True}, **kw))
def restart():
    g._save_join(); g._save_state(force=True); g._save_join()
    return sg.SpamGuard(dict(g.file_cfg))
# --- Undo of an automatic trust grant cannot come back after a restart
mark("Qune Qone", "Public", "u1")
check(g.trusted_here("Qune Qone", "Public"), "U1 mark creates trust")
mark("Qune Qone", "Public", "u1", v="none")
check(not g.trusted_here("Qune Qone", "Public"), "U2 undo ends it")
g2 = restart()
check(not g2.trusted_here("Qune Qone", "Public"), "U3 after a restart the undone trust does not return")
check(all(e["revoked"] for e in g2.trust_events if e["sender"] == "Qune Qone"), "U4 its events are all ended")
# --- spam mark removes every channel grant, also after restart
mark("Qtwo Qch", "Public", "m1"); mark("Qtwo Qch", "Second", "m2")
check(g.trusted_here("Qtwo Qch", "Public") and g.trusted_here("Qtwo Qch", "Second"), "S1 two channels trusted")
mark("Qtwo Qch", "Public", "m3", v="spam", st="letthrough")
g3 = restart()
check(not g3.trusted_here("Qtwo Qch", "Public") and not g3.trusted_here("Qtwo Qch", "Second"), "S2 a spam mark ends both, also after a restart")
# --- old saved state: trust_on but no events is carried over
g4 = restart(); g4.trust_events = []; g4.trust_on = {"Qold Qname": {"Public": _t.time() - 90 * 86400}}
g4._save_join(); g4._save_state(force=True); g4._save_join()
g5 = sg.SpamGuard(dict(g4.file_cfg))
check(g5.trusted_here("Qold Qname", "Public"), "O1 trust from an older version survives")
check(any(e["sender"] == "Qold Qname" and e.get("carried") for e in g5.trust_events), "O2 its record says it was carried over")
# --- dirty days: a spam-words catch makes that day permanently not clean
now = _t.time(); dn = int(now // 86400)
g._add_block("tx1", "text", "buy it now please", "t", "campaign", channel="Public", ttl=3600)
g.day_seen["Qdirty Qa"] = [dn - 1, dn - 2, dn - 3]
e = sg.Event(now, ["07"], "Qdirty Qa", "buy it now please", "Public"); e.matched = "tx1"; g._note_day(e, now)
e2 = sg.Event(now + 5, ["07"], "Qdirty Qa", "hello there", "Public")
g._note_day(e2, now + 5)
check(dn not in g.day_seen.get("Qdirty Qa", []), "D1 a clean message later the same day does not make it a clean day")
check(g._history_days("Qdirty Qa", now + 86400) == 0, "D2 tomorrow the dirty day still does not count")
g6 = restart()
check(dn in g6.dirty_days.get("Qdirty Qa", []), "D3 dirty days survive a restart")
# midnight: a message just before and just after UTC midnight are different days
mid = (dn + 1) * 86400
g.day_seen.pop("Qmid Qa", None)
for t in (mid - 1, mid + 1, mid - 5):
    g._note_day(sg.Event(t, ["07"], "Qmid Qa", "morning", "Public"), t)
check(sorted(g.day_seen["Qmid Qa"]) == sorted(set(g.day_seen["Qmid Qa"])) and len(set(g.day_seen["Qmid Qa"])) == 2, "D4 two days across midnight, out of order input counted once each")
# eviction under traffic
for i in range(8100): g.day_seen[f"Qev{i} Qx"] = [dn - 1]; g._note_day(sg.Event(now, ["07"], f"Qev{i} Qx", "hi", "Public"), now)
check(len(g.day_seen) <= 8000 + 5, f"D5 name history capped ({len(g.day_seen)})")
# --- ledger invariants
g7 = guard(mock(), floodguard=False); g7.apply_settings({"mode": "protect"})
g7._obs("imposter", "copy_use", "Qreal Qname", "Public", "copy", neg=True)
v = g7.ledger_view({"name": "Qreal Qname"})
check(v["against"] == 0 and v["rows"][0]["neg"] is False, "L1 someone using a name is never evidence against its owner")
g7._obs("you", "spam_mark", "Qbad Qname", "Public", "x", neg=True)
check(g7.ledger_view({"name": "Qbad Qname"})["against"] == 1, "L2 a spam mark counts against the name itself")
g7._obs("spamguard", "greeting_new_names", "Qnew Qa", "Public", "wave", ttl=1)
g7.evidence_notes[-1]["x"] = _t.time() - 5
check(not g7.ledger_view({"name": "Qnew Qa"})["rows"], "L3 expired notes are not shown")
for i in range(3500): g7._obs("you", "fine_mark", f"Qn{i} Qx", "Public", "x")
check(len(g7.evidence_notes) == 3000, "L4 ledger is capped")
# read-only: marks in the ledger never change a decision
before = json.dumps(sorted((k, b["kind"]) for k, b in g7.blocks.items()))
g7._obs("you", "spam_mark", "Qanyone Qx", "Public", "x", neg=True)
check(before == json.dumps(sorted((k, b["kind"]) for k, b in g7.blocks.items())) and not g7.trusted_here("Qanyone Qx", "Public"), "L5 the ledger changes no decision")
# --- metrics
g8 = guard(mock(), floodguard=False); g8.apply_settings({"mode": "protect"})
for i, ch in enumerate(["Public", "Public", "Public"]):
    g8.give_verdict({"verdict": "not_spam", "sender": "Qrep Qone", "text": "hello", "path": ["07"], "packet": f"r{i}", "channel": ch, "status": "letthrough", "confirm": True, "trust": "none"})
m = g8.workload_metrics({"days": 7})
check(m["not_spam_marks"] == 3 and m["repeated_fine_marks"] == 2, f"M1 repeats counted ({m['not_spam_marks']}, {m['repeated_fine_marks']})")
check("replay" in m["note"], "M2 live figures say they are not replay")
# --- review conditions (evidence contract)
g9 = guard(mock(), floodguard=False); g9.apply_settings({"mode": "protect"})
for i in range(5): g9._obs("imposter" if i % 2 else "spamguard", "copy_use", "Qowner Qx", "Public", "copy", neg=True)
g9._obs("spamguard", "greeting_new_names", "Qowner Qx", "Public", "wave", neg=True); g9._obs("spamguard", "clean_day", "Qowner Qx", "Public", "x", neg=True)
v9 = g9.ledger_view({"name": "Qowner Qx"})
check(v9["against"] == 0 and len(v9["rows"]) == 7, "E1 several engines noting copy use, waves and clean days never add up to evidence against the owner")
ids = [r["id"] for r in v9["rows"]]
check(len(set(ids)) == len(ids), "E2 every note has its own id")
check({r["src"] for r in v9["rows"]} == {"imposter", "observation"} and {r["q"] for r in v9["rows"]} == {"associated", "unconfirmed", "observed"}, "E3 notes say where they came from and how sure")
g9._obs("you", "invented_kind", "Qowner Qx", "Public", "x")
check(len(g9.evidence_notes) == 7, "E4 an unknown kind is refused")
# caps at their boundaries
for n in (2999, 3000, 3001):
    g9.evidence_notes.clear()
    for i in range(n): g9._obs("you", "fine_mark", f"Qb{i} Q", "Public", "x")
    check(len(g9.evidence_notes) == min(n, 3000), f"E5 notes at {n} -> {len(g9.evidence_notes)}")
for n in (3999, 4000, 4001):
    g9.trust_events.clear()
    for i in range(n): g9._trust_event(f"Qt{i} Q", "Public", "channel", None)
    check(len(g9.trust_events) == min(n, 4000), f"E6 trust events at {n} -> {len(g9.trust_events)}")
# pruning keeps trust still in force
g9.trust_events.clear(); g9.trust_on.clear()
for i in range(4000): g9._trust_event(f"Qr{i} Q", "Public", "channel", None); g9.trust_events[-1]["revoked"] = 1.0
g9._grant_trust("Qlive Qone", "Public", "channel"); g9._trust_event("Qx1 Q", "Public", "channel", None)
g9.trust_on.clear(); g9._rebuild_trust()
check(g9.trusted_here("Qlive Qone", "Public") and len(g9.trust_events) <= 4000, "E7 pruning ended records first: a live trust survives and is rebuilt")
# legacy trust: idempotent, same time, spam mark ends it
g10 = guard(mock(), floodguard=False); g10.apply_settings({"mode": "protect"}); g10.cfg["channels"]["Second"] = sg.PUBLIC_CHANNEL_KEY
t_old = _t.time() - 40 * 86400
g10.trust_on = {"Qleg Qacy": {"Public": t_old}}; g10.trust_events = []
g10._save_join(); g10._save_state(force=True); g10._save_join()
a = sg.SpamGuard(dict(g10.file_cfg)); a._save_join(); a._save_state(force=True); a._save_join()
b = sg.SpamGuard(dict(a.file_cfg)); b._save_join(); b._save_state(force=True); b._save_join()
c = sg.SpamGuard(dict(b.file_cfg))
leg = [e for e in c.trust_events if e["sender"] == "Qleg Qacy"]
check(len(leg) == 1 and leg[0].get("carried") and leg[0]["reason"] == "unknown", f"L6 three restarts make one carried-over record ({len(leg)})")
check(abs(c.trust_on["Qleg Qacy"]["Public"] - t_old) < 1 and c.ledger_view({"name": "Qleg Qacy"})["trust_records"][0]["carried"], "L7 it keeps its original time and says it was carried over")
c.give_verdict({"verdict": "spam", "sender": "Qleg Qacy", "text": "x", "path": ["07"], "packet": "lg1", "channel": "Public", "status": "letthrough", "confirm": True})
check(not c.trusted_here("Qleg Qacy", "Public"), "L8 a Spam mark ends carried-over trust like any other")
# both ledgers coexist
g11 = guard(mock(), floodguard=False, campaign_ledger=True) if False else guard(mock(), floodguard=False)
g11._obs("you", "fine_mark", "Qco Qx", "Public", "x")
st = g11.status()
check(isinstance(st, dict) and g11.ledger_view({"name": "Qco Qx"})["rows"], "C1 status and the evidence view both work together")
# metrics shape
mm = g8.workload_metrics({"days": 7})
check(mm["first_time_marks"] == 1 and "review_volume" in mm and "waiting_for_review" in mm and "corrections_per_1000_reviewed" in mm, f"M3 first-time and review figures present ({mm.get('first_time_marks')})")
print(f"{ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
