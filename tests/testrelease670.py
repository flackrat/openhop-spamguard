# 6.67.0 server side of the page work: the figures in the quality report carry the messages behind them, the time to
# the first catch and names held on more than one day are reported as plainly defined readings, the summary says
# whether an attack is on, and the Experimental settings that are on are listed. Made-up data only.
import time, logging
from harness import *
logging.disable(logging.WARNING)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
T = (int(time.time() // 86400) - 1) * 86400 + 43200   # midday yesterday (UTC), so the test does not depend on the time of day
m = mock(); g = guard(m, floodguard=False)
def row(sender, text, ago, caught=None, kind=None, packet=None):
    return {"sender": sender, "text": text, "ts": T - ago, "packet": packet, "caught_by": caught, "caught_kind": kind, "own": False}
rows = [row("Bot One", "buy now", 7200, None, None, "p1"),            # heard first, got through
        row("Bot One", "buy now again", 3600, "k1", "text", "p2"),   # first catch an hour later
        row("Bot One", "buy now once more", 1800, "k1", "text", "p0"),
        row("Bot Two", "cheap stuff earlier", 100000, "k2", "text", "p6"),
        row("Bot Two", "cheap stuff", 600, "k2", "text", "p3"),      # caught straight away
        row("Pat Lane", "evening all", 500, "k3", "text", "p4"),     # a genuine message held
        row("Pat Lane", "any news", 400, None, None, "p5")]
g._q_rows = lambda days: (rows, "log")
g.labels = {"p1": "spam", "p2": "spam", "p0": "spam", "p3": "spam", "p6": "spam", "p4": "not_spam"}
q = g.quality_report(7)
check(q["wrongly_held"] == 1 and q["packets"]["wrong"] == ["p4"], "the genuine message held is listed: %s" % q["packets"])
check(q["packets"]["missed"] == ["p1"] and "p1" in q["packets"]["through"], "the spam that got through is listed: %s" % q["packets"])
check(set(q["packets"]["caught"]) == {"p2", "p0", "p3", "p4", "p6"}, "the held messages are listed")
fam = [f for f in q["families"] if f["kind"] == "text"][0]
check(fam["genuine_packets"] == ["p4"], "and the genuine ones per family: %s" % fam)
d = q["delay"]
check(d["samples"] == 3 and d["never_caught"] == 0 and d["longest_s"] == 3600 and d["median_s"] == 0 and d["p90_s"] == 3600 and d["method"] == 2, "delay counted per spam episode (Bot One once, Bot Two in two episodes more than six hours apart): %s" % d)
check(d["median_s"] is not None and d["longest_s"] >= d["median_s"], "median and longest: %s" % d)
check(q["repeat_names"] == 1, "one name held on more than one day: %s" % q["repeat_names"])
# no answers, nothing claimed
g2 = guard(mock(), floodguard=False); g2._q_rows = lambda days: ([row("A B", "hi", 100, "k", "text", "z1")], "log"); g2.labels = {}
q2 = g2.quality_report(7)
check(q2["delay"]["samples"] == 0 and q2["delay"]["median_s"] is None, "no answers, no delay figure: %s" % q2["delay"])
# 6.68.0: a genuine message held and marked Not spam is not the first catch of a name later called spam
g3 = guard(mock(), floodguard=False); T3 = T
rows3 = [row("Mix Up", "hello there", 7200, "k1", "text", "m1"),      # genuine, held by mistake, marked Not spam
         row("Mix Up", "cheap pills now", 3600, None, None, "m2"),    # spam, got through
         row("Mix Up", "cheap pills again", 600, "k1", "text", "m3")] # spam, first real catch
g3._q_rows = lambda days: (rows3, "log"); g3.labels = {"m1": "not_spam", "m2": "spam", "m3": "spam"}
q3 = g3.quality_report(7)
check(q3["delay"]["samples"] == 1 and q3["delay"]["longest_s"] == 3000, "delay runs from the first spam message to the first real catch; the genuine message held earlier does not start it: %s" % q3["delay"])
check(q3["through_before_first_catch"] == 1, "and the spam that got through before it is counted: %s" % q3["through_before_first_catch"])
# 6.69.0: first stop (the first copy openHop really dropped) and names whose holds were cleared as genuine
rows4 = [dict(r) for r in rows3]; rows4[2]["openhop_policy_dropped"] = True; rows4[0]["openhop_policy_dropped"] = True
g3._q_rows = lambda days: (rows4, "log"); g3._qr_cache = (0.0, None)
d4 = g3.quality_report(7)["delay"]
check(d4["enforced_samples"] == 1 and d4["enforced_longest_s"] == 3000, "first stop runs to the first copy openHop dropped, not the cleared hold: %s" % d4)
check(d4["released_names"] == 1 and d4["released_messages"] == 1, "a name with a hold you cleared is counted as held then cleared: %s" % d4)
g3._q_rows = lambda days: (rows3, "log"); g3._qr_cache = (0.0, None)
check(g3.quality_report(7)["delay"]["enforced_samples"] == 0, "no openHop drop recorded, no first-stop figure")
# 6.69.0: when the packet answer and the sender-and-text answer disagree, the packet answer decides
g5 = guard(mock(), floodguard=False)
rows5 = [row("Twin", "same words", 5000, "k1", "text", "t1"), row("Twin", "same words", 100, None, None, "t2")]
g5._q_rows = lambda days: (rows5, "log")
g5.labels = {"t1": "spam", "Twin|same words": "not_spam", "t2": "spam"}
q5 = g5.quality_report(7)
check(q5["delay"]["names"] == 1 and q5["wrongly_held"] == 0, "a packet answer of spam beats a conflicting sender-and-text answer: %s" % q5["delay"])
g5.labels = {"t1": "not_spam", "Twin|same words": "spam", "t2": "spam"}; g5._qr_cache = (0.0, None)
q5b = g5.quality_report(7)
check(q5b["wrongly_held"] == 1 and q5b["delay"]["never_caught"] == 1, "and a packet answer of not spam beats it the other way: %s" % q5b["delay"])
# the summary says whether an attack is on
g._add_block("k9", "text", "buy now please", "t", "campaign", channel="Public", ttl=3600)
check(g.status()["summary"]["attack_now"] is True, "a campaign block in place means an attack is on")
check("attack_now" in g.status()["summary"], "attack_now is in the summary")
# Experimental settings on
g.cfg["newcomer_relief"] = True
check(any("newcomers" in x.lower() for x in g.experimental_on()), "an Experimental setting that is on is listed: %s" % g.experimental_on())
g.cfg["newcomer_relief"] = False
check(not any("newcomers" in x.lower() for x in g.experimental_on()), "and not when it is off")
check("experimental_on" in g.status(), "the status carries the list")
ac = g.status().get("advert_check") or {}
check("on" in ac and "ignored" in ac, "the status says whether advert signatures are checked: %s" % ac)
g.VERIFY_ADVERTS = True
check(g.status()["advert_check"]["on"] == (sg._eddsa is not None), "on when the library is there")
g.VERIFY_ADVERTS = False
check(g.status()["advert_check"]["on"] is False, "off when the check is switched off")
check(g.status()["advert_check"]["state"] == "off", "and says it is switched off, not unavailable")
sg_e = sg._eddsa; sg._eddsa = None; g.VERIFY_ADVERTS = True
check(g.status()["advert_check"]["state"] == "unavailable", "unavailable when the library is missing")
sg._eddsa = sg_e

# 6.70.0: earlier ordinary chat under a name does not start the clock; a quiet gap of six hours splits episodes
g5 = guard(mock(), floodguard=False)
rows5 = [row("Chatty Pal", "morning all", 200000, None, None, "c1"),     # ordinary chat two days earlier, unmarked
         row("Chatty Pal", "buy now", 5000, None, None, "c2"),           # first spam message
         row("Chatty Pal", "buy now more", 2000, "k1", "text", "c3")]    # first hold
g5._q_rows = lambda days: (rows5, "log"); g5.labels = {"c2": "spam", "c3": "spam"}
d5 = g5.quality_report(7)["delay"]
check(d5["samples"] == 1 and d5["longest_s"] == 3000, "the clock starts at the first spam message, not the first message ever heard under the name: %s" % d5)
rows6 = [row("Two Bursts", "ad one", 120000, "k1", "text", "b1"), row("Two Bursts", "ad two", 90000, None, None, "b2"), row("Two Bursts", "ad three", 85000, "k1", "text", "b3")]
g6 = guard(mock(), floodguard=False); g6._q_rows = lambda days: (rows6, "log"); g6.labels = {"b1": "spam", "b2": "spam", "b3": "spam"}
d6 = g6.quality_report(7)["delay"]
check(d6["samples"] == 2 and d6["longest_s"] == 5000 and d6["never_caught"] == 0, "two episodes with a gap over six hours between them are two samples: %s" % d6)
rows7 = [row("Never Held", "ad", 4000, None, None, "n1")]
g7 = guard(mock(), floodguard=False); g7._q_rows = lambda days: (rows7, "log"); g7.labels = {"n1": "spam"}
d7 = g7.quality_report(7)["delay"]
check(d7["samples"] == 0 and d7["never_caught"] == 1, "an episode with no hold is counted apart: %s" % d7)

print(f"{ok} passed, {fail} failed")
import sys; sys.exit(1 if fail else 0)
