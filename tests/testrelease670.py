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
check(d["names"] == 2 and d["never_caught"] == 0 and d["longest_s"] == 3600, "delay counted for the two names you called spam: %s" % d)
check(d["median_s"] is not None and d["longest_s"] >= d["median_s"], "median and longest: %s" % d)
check(q["repeat_names"] == 1, "one name held on more than one day: %s" % q["repeat_names"])
# no answers, nothing claimed
g2 = guard(mock(), floodguard=False); g2._q_rows = lambda days: ([row("A B", "hi", 100, "k", "text", "z1")], "log"); g2.labels = {}
q2 = g2.quality_report(7)
check(q2["delay"]["names"] == 0 and q2["delay"]["median_s"] is None, "no answers, no delay figure: %s" % q2["delay"])
# 6.68.0: a genuine message held and marked Not spam is not the first catch of a name later called spam
g3 = guard(mock(), floodguard=False); T3 = T
rows3 = [row("Mix Up", "hello there", 7200, "k1", "text", "m1"),      # genuine, held by mistake, marked Not spam
         row("Mix Up", "cheap pills now", 3600, None, None, "m2"),    # spam, got through
         row("Mix Up", "cheap pills again", 600, "k1", "text", "m3")] # spam, first real catch
g3._q_rows = lambda days: (rows3, "log"); g3.labels = {"m1": "not_spam", "m2": "spam", "m3": "spam"}
q3 = g3.quality_report(7)
check(q3["delay"]["names"] == 1 and q3["delay"]["longest_s"] == 6600, "delay runs to the first real catch, not the mistaken hold: %s" % q3["delay"])
check(q3["through_before_first_catch"] == 1, "and the spam that got through before it is counted: %s" % q3["through_before_first_catch"])
# the summary says whether an attack is on
g._add_block("k9", "text", "buy now please", "t", "campaign", channel="Public", ttl=3600)
check(g.status()["summary"]["attack_now"] is True, "a campaign block in place means an attack is on")
check("attack_now" in g.status()["summary"], "attack_now is in the summary")
# Experimental settings on
g.cfg["repeat_discount"] = True
check(any("repeat" in x.lower() for x in g.experimental_on()), "an Experimental setting that is on is listed: %s" % g.experimental_on())
g.cfg["repeat_discount"] = False
check(not any("repeat" in x.lower() for x in g.experimental_on()), "and not when it is off")
check("experimental_on" in g.status(), "the status carries the list")
ac = g.status().get("advert_check") or {}
check("on" in ac and "ignored" in ac, "the status says whether advert signatures are checked: %s" % ac)
g.VERIFY_ADVERTS = True
check(g.status()["advert_check"]["on"] == (sg._eddsa is not None), "on when the library is there")
g.VERIFY_ADVERTS = False
check(g.status()["advert_check"]["on"] is False, "off when the check is switched off")
print(f"{ok} passed, {fail} failed")
import sys; sys.exit(1 if fail else 0)
