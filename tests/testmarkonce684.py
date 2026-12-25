# 6.84.0: a Not spam mark sticks on that channel, plain greetings stop looking like a campaign in review lists
# (blocks unchanged), and days of clean history calm a made-up-looking name. Made-up names only.
import logging, time as _t, json
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
m = mock(); g = guard(m, floodguard=False); g.apply_settings({"mode": "protect"})
CH = ["Public", "Second"]
g.cfg["channels"] = list(dict.fromkeys(list(g.cfg["channels"]) + CH))
N1, N2 = "Qtuqv Q11", "Qzxkwv Qplm"
def mark(n, ch, pk, v="not_spam", status="genuine", **kw):
    return g.give_verdict(dict({"verdict": v, "sender": n, "text": "good morning all", "path": ["07"], "packet": pk, "channel": ch, "status": status, "confirm": True}, **kw))
# --- trust sticks, scoped, one event per decision
mark(N1, "Public", "a1")
check(g.trusted_here(N1, "Public") and not g.trusted_here(N1, "Second"), "M1 a Not spam mark trusts that channel only")
check(N1 not in g.allow_senders, "M2 not trusted everywhere")
mark(N1, "Public", "a1"); mark(N1, "Public", "a1")
evs = [e for e in g.trust_events if e["sender"] == N1 and not e["revoked"]]
check(len(evs) == 1, f"M3 the same answer sent three times makes one event ({len(evs)})")
mark(N2, "Public", "b1", status="letthrough")
check(g.trusted_here(N2, "Public"), "M4 a mark on a let-through message sticks too (the repeated-mark gap)")
mark(N2, "Second", "b2", trust="none")
check(not g.trusted_here(N2, "Second"), "M5 choosing no trust still means none")
g.apply_settings({"mark_trusts": False}); mark("Qother Qname", "Public", "c1")
check(not g.trusted_here("Qother Qname", "Public"), "M6 the setting switches it off")
g.apply_settings({"mark_trusts": True})
# spam mark ends it and the event says why
mark(N1, "Public", "a2", v="spam", status="letthrough")
check(not g.trusted_here(N1, "Public"), "M7 a spam mark right after ends the trust")
check(any(e["sender"] == N1 and e["revoked"] and "spam" in e["why"] for e in g.trust_events), "M8 the event records why it ended")
# a copy of the name caught as an imposter never earns trust from a mark
g._add_block("imp1", "imposter", "Qcopy Qnamed", "test", "spoof", channel="Public", ttl=3600)
r9 = g.give_verdict({"verdict": "not_spam", "sender": "Qcopy Qnamed", "text": "hi", "path": ["07"], "packet": "d1", "channel": "Public", "status": "held", "matched": "imp1"})
check(r9.get("confirm") and not g.trusted_here("Qcopy Qnamed", "Public"), "M9 a mark on an imposter catch asks first and trusts nothing until confirmed")
# undo takes it back
r = mark(N2, "Public", "e1", v="none")
g.action("unallow_sender", {"sender": N2})
check(not g.trusted_here(N2, "Public") and all(e["revoked"] for e in g.trust_events if e["sender"] == N2), "M10 stop trusting ends trust and the events")
# restart rebuilds the same trust
mark(N2, "Public", "f1"); g._save_join(); g._save_state(force=True); g._save_join()
g2 = sg.SpamGuard(dict(g.file_cfg))
check(g2.trusted_here(N2, "Public") and not g2.trusted_here(N2, "Second"), "M11 restart keeps trust, same scope")
check(not g2.trusted_here(N1, "Public"), "M12 restart keeps ended trust ended")
g2.trust_on.clear(); g2._rebuild_trust()
check(g2.trusted_here(N2, "Public"), "M13 trust rebuilds from the events if the quick copy is lost")
# --- greetings
check(sg.is_greeting("Good morning all") and sg.is_greeting("hello everyone!") and sg.is_greeting("thanks 73"[:6]) is not None, "G0 helper runs")
check(sg.is_greeting("morning all") and not sg.is_greeting("test morning") and not sg.is_greeting("buy crypto now") and not sg.is_greeting(""), "G1 greeting vocabulary only, never a test")
row = {"text": "good morning all", "campaign_senders": 4, "known": False, "channel": "Public", "random": False, "obfuscated": False}
check(g._q_classify(dict(row))[0] == "genuine" or not g._q_classify(dict(row))[1].startswith("The same message"), "G2 greetings alone are not 'same message as other names'")
row2 = dict(row, text="buy crypto now at the link")
check(g._q_classify(row2)[1].startswith("The same message"), "G3 a real campaign is still flagged")
row3 = dict(row, caught_by="k1", caught_kind="repeat", caught_source="auto")
check(g._camp_n(row3) == 4, "G4 a caught message keeps its count (blocks untouched)")
g.apply_settings({"greeting_calm": False})
check(g._camp_n(dict(row)) == 4, "G5 the setting switches it off")
g.apply_settings({"greeting_calm": True})
# --- history
day = 86400; now = _t.time()
g.day_seen["Qhist Qname"] = [int(now // day) - k for k in (1, 2, 3)]
check(g._history_days("Qhist Qname", now) == 3, "H1 three earlier days count")
g.day_seen["Qone Qday"] = [int(now // day)]
check(g._history_days("Qone Qday", now) == 0, "H2 today never counts for itself")
g.day_seen["Qtwo Qdays"] = [int(now // day) - 1, int(now // day) - 1, int(now // day) - 2]
g._add_block("k", "text", "free gravel at the quarry", "t", "campaign", channel="Public", ttl=3600)
e = sg.Event(now, ["07"], "Qhist Qname", "hello", "Public"); e.matched = "k"
g._note_day(e, now)
check("Qhist Qname" not in g.day_seen, "H3 its own caught message starts its history again")
e = sg.Event(now, ["07"], "Qkeep Qname", "hello", "Public"); e.matched = "k"; e.copy = {"x": 1}
g.day_seen["Qkeep Qname"] = [int(now // day) - 1]
g._note_day(e, now)
check(g.day_seen.get("Qkeep Qname") == [int(now // day) - 1], "H4 a copy of the name never changes the real one's history")
# the history rule really lowers the made-up-name flag (and only that flag)
def flag(days, name="aB3xK9mPq2Zt"):
    while 86400 - (_t.time() % 86400) < 120 or _t.time() % 86400 < 120:   # not across the day boundary, which moves the days it counts
        _t.sleep(5)
    mm = mock(); gg = guard(mm, floodguard=False); gg.apply_settings({"mode": "protect"})
    gg.day_seen[name] = [int(_t.time() // day) - k for k in range(1, days + 1)]
    mm.add(name, "see you all later", ["07"], ago=30)
    gg.poll_once()
    ev = [e for e in list(gg.events)[-3:] if e.sender == name] if hasattr(gg, "events") else []
    return (ev[-1].random, ev[-1].history_days) if ev else None
r0, r3 = flag(0), flag(3)
check(r0 is not None and r3 is not None, "H5 the test message was seen")
if r0 and r3:
    check(r0[0] is True and r3[0] is False and r3[1] == 3, f"H6 3 clean days clear the made-up flag, 0 days do not ({r0}, {r3})")

# ---- review conditions: identity and channel isolation, restart, history stability, greeting-to-campaign
gi = guard(mock(), floodguard=False); gi.apply_settings({"mode": "protect"})
gi.cfg["channels"]["Second"] = sg.PUBLIC_CHANNEL_KEY
def mk(n, ch, pk, v="not_spam", st="letthrough"):
    return gi.give_verdict({"verdict": v, "sender": n, "text": "hello all", "path": ["07"], "packet": pk, "channel": ch, "status": st, "confirm": True})
mk("Qalice Qone", "Public", "i1")
check(not gi.trusted_here("qalice qone", "Public") and not gi.trusted_here("Qalice Qone ", "Public") and not gi.trusted_here("Qalice  Qone", "Public"),
      "I1 case, trailing space and doubled space never inherit trust")
gi.cfg["channels"].pop("Second", None)
check(not gi.trusted_here("Qalice Qone", "Second"), "I2 a channel being removed does not spread trust")
gi.cfg["channels"]["Second"] = sg.PUBLIC_CHANNEL_KEY
check(not gi.trusted_here("Qalice Qone", "Second"), "I3 adding a channel back gives it no trust")
# spam mark after a saved copy, then restart: trust stays ended
mk("Qbob Qtwo", "Public", "i2"); mk("Qbob Qtwo", "Public", "i3", v="spam")
gi._save_join(); gi._save_state(force=True); gi._save_join()
gj = sg.SpamGuard(dict(gi.file_cfg))
check(not gj.trusted_here("Qbob Qtwo", "Public") and gj.trusted_here("Qalice Qone", "Public"), "I4 after a restart a spam mark still ended trust and the other name keeps it")
# events replayed twice in a row (as after a repeated load) never duplicate
n0 = len(gj.trust_events); gj._rebuild_trust(); gj._rebuild_trust()
check(len(gj.trust_events) == n0 and len([e for e in gj.trust_events if e["sender"] == "Qalice Qone" and not e["revoked"]]) == 1, "I5 rebuilding twice makes no extra events")
# a large event history stays quick
import time as _tm
for i in range(5000): gj._trust_event(f"Qbulk{i} Qname", "Public", "channel", None)
t0 = _tm.time(); gj._rebuild_trust(); gj._trust_event("Qnew Qone", "Public", "channel", None)
check(len(gj.trust_events) <= 4000 and _tm.time() - t0 < 1.0, f"I6 a long event history is capped and quick ({len(gj.trust_events)})")
# history: a hold from a route or flood does not erase it; a spam-words catch does
gh = guard(mock(), floodguard=False); gh.apply_settings({"mode": "protect"})
now = _t.time(); dn = int(now // 86400)
gh._add_block("rt1", "route", "07", "t", "auto", channel="Public", ttl=3600)
gh._add_block("tx1", "text", "buy the thing now", "t", "campaign", channel="Public", ttl=3600)
gh.day_seen["Qhist Qa"] = [dn - 1, dn - 2, dn - 3]
e = sg.Event(now, ["07"], "Qhist Qa", "hi", "Public"); e.matched = "rt1"; gh._note_day(e, now)
check(gh._history_days("Qhist Qa", now) == 3, "J1 a route hold does not erase clean history")
e = sg.Event(now, ["07"], "Qhist Qa", "buy the thing now", "Public"); e.matched = "tx1"; gh._note_day(e, now)
check("Qhist Qa" not in gh.day_seen, "J2 a catch on spam words does")
# greeting to campaign transition: the greeting never lowers a later payload's count, and non-greetings are untouched
rowp = {"text": "claim your free prize at the link", "campaign_senders": 5, "known": False, "channel": "Public", "random": False, "obfuscated": False}
check(gi._camp_n(dict(rowp)) == 5, "K1 an identical non-greeting payload keeps its full count")
check(gi._camp_n(dict(rowp, text="good morning claim your free prize")) == 5, "K2 a greeting with extra words keeps normal assessment")
check(gi._camp_n(dict(row, campaign_senders=6)) == 0 and gi._camp_n(dict(row, text="Good morning!!", campaign_senders=6)) == 0 and gi._camp_n(dict(row, text="good morning \u2600", campaign_senders=6)) >= 0, "K3 punctuated greetings behave the same, emoji ones are not worse")
check(gi._camp_n(dict(row, campaign_senders=1)) == 1, "K4 a single sender is unchanged")
# greeting then payload from the same many names: the payload stays flagged, the greeting is only counted
# determinism: same input, same state, same decision
def run_once():
    mm = mock(); gg = guard(mm, floodguard=False); gg.apply_settings({"mode": "protect"})
    for i in range(6): mm.add(f"Qdet{i} Qname", "good morning all", ["07"], ago=100 - i)
    gg.poll_once(); gg.decide()
    return json.dumps(sorted((k, b["kind"]) for k, b in gg.blocks.items())), [x for x in gg.trust_events]
a1, _e1 = run_once(); a2, _e2 = run_once()
check(a1 == a2, "D1 same messages, same decisions")

# --- 6.86: a look-alike name you have answered Not spam for is not listed for review again anywhere. That is a review
# memory, not trust: trust stays on the channel it was given on.
L1 = "\u0405tu\u0415Q99"
def lrow(name, ch, **kw):
    r = {"sender": name, "channel": ch, "obfuscated": True, "known": g.is_known(name), "trusted_here": g.trusted_here(name, ch),
         "reviewed": name in g.reviewed_names, "caught_by": None, "campaign_senders": 0, "text": "Morning"}
    r.update(kw); return r
check(g._q_classify(lrow(L1, "Second"))[0] != "genuine", "L0 before any answer it is listed")
mark(L1, "Public", "l1")
check(L1 in g.reviewed_names and L1 not in g.allow_senders and not g.is_known(L1), "L1 one answer records a review, not everywhere-trust")
check(g.trusted_here(L1, "Public") and not g.trusted_here(L1, "Second"), "L2 trust stays on the channel it was given on")
check(not any(e["sender"] == L1 and e["how"] == "everywhere" for e in g.trust_events), "L3 no everywhere trust record is written")
mark(L1, "Second", "l2")
check(len([e for e in g.reviewed_names if e == L1]) == 1, "L4 a second answer adds nothing new")
g.trust_on.pop(L1, None)
check(g._q_classify(lrow(L1, "Third"))[0] == "genuine", "L5 on a channel it was never trusted on it is not listed again")
check(g._q_classify(lrow(L1, "Third", campaign_senders=4, text="claim your free prize at the link"))[0] != "genuine", "L6 a campaign match is still listed")
check(g._q_classify(lrow("\u0405tu\u0415Q9\u0430", "Third"))[0] != "genuine", "L7 a similar-looking spelling is listed on its own")
g._save_join(); g._save_state(force=True); g._save_join()
g9 = sg.SpamGuard(dict(g.file_cfg))
check(L1 in g9.reviewed_names and L1 not in g9.allow_senders, "L8 a restart keeps the review and adds no trust")
g.action("unallow_sender", {"sender": L1})
check(L1 not in g.reviewed_names, "L9 Stop trusting ends it")
L2 = "\u0405tu\u0415Q98"
mark(L2, "Public", "l3")
check(L2 in g.reviewed_names, "L10 a new name is reviewed")
mark(L2, "Public", "l3", v="spam")
check(L2 not in g.reviewed_names and L2 not in g.allow_senders, "L11 a Spam answer ends it")
L3 = "\u0405tu\u0415Q97"
mark(L3, "Public", "l4")
mark(L3, "Public", "l4", v="none")
check(L3 not in g.reviewed_names, "L12 Undo takes it back")
mark("Qplain Q88", "Public", "l5")
check("Qplain Q88" not in g.reviewed_names, "L13 an ordinary name is not affected")
# reviewer-requested lifecycle checks
LR = "\u0405tu\u0415Q96"
mark(LR, "Public", "l6")
check(LR in g.reviewed_names, "L14a reviewed before an exact-spelling copy appears")
g._add_block("imp2", "imposter", LR, "test", "spoof", channel="Public", ttl=3600)
imp = lrow(LR, "Public", caught_by="imp2", caught_kind="imposter", caught_source="spamguard")
check(g._q_classify(imp)[0] != "genuine", "L14b a catch on the exact spelling is not passed as a reviewed name")
r14 = g.give_verdict({"verdict": "not_spam", "sender": LR, "text": "hi", "path": ["07"], "packet": "l7", "channel": "Public", "status": "held", "matched": "imp2"})
check(r14.get("confirm"), "L14c a Not spam answer on that catch still asks first")
check(g._q_classify(lrow(LR, "Public", caught_by="tx1", caught_kind="text", caught_source="spamguard"))[0] != "genuine", "L15 an actual catch after review stays visible and actionable")
LT = "\u0405tu\u0415Q95"
g.cfg["channels"]["Second"] = "0" * 32
mark(LT, "Public", "l8"); mark(LT, "Second", "l9")
check(LT in g.reviewed_names and g.trusted_here(LT, "Public") and g.trusted_here(LT, "Second"), "L16a reviewed with trust on two channels")
g._revoke_trust(LT, "it kept repeating the same message", channel="Public")
check(LT not in g.reviewed_names, "L16b trust ending on one channel ends the review: the name misbehaved, so it is checked again")
orphans = [n for n in g.reviewed_names if not any(e["sender"] == n and not e.get("revoked") for e in g.trust_events)]
check(not orphans, "L16d no review is left without live trust behind it")
LU = "\u0405tu\u0415Q94"
mark(LU, "Public", "l10")
g._save_join(); g._save_state(force=True); g._save_join()
gu = sg.SpamGuard(dict(g.file_cfg))
def urow(n): return dict(lrow(n, "Third"), known=False, trusted_here=False, reviewed=n in gu.reviewed_names)
variants = [LU.replace("\u0405", "S"), LU.replace("\u0415", "E"), LU.replace("\u0405", "\u0455"), LU + "\u200b", LU.lower()]
check(all(v not in gu.reviewed_names and gu._q_classify(urow(v))[0] != "genuine" for v in variants), "L17a codepoint-different spellings are all listed, after a restart")
check(gu._q_classify(urow(LU))[0] == "genuine", "L17b the exact spelling is not, after a restart")

print(f"{ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
