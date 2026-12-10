# 6.70.0 page and reporting changes that need no browser: repeated log lines fold into one with a count, the Evidence wording
# agrees with itself, Health shows its reason beside the badge, the map has no switch for rough guesses, the wide-screen and
# touch sizes are in place. Made-up data only.
import os, re, time, logging
from harness import *
logging.disable(logging.WARNING)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
UI = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ui.html")).read()
m = mock(); g = guard(m, floodguard=False)
n0 = len(g.activity)
g.note("Kept blocking text \"hello there\": it is still catching spam, so it was renewed", fold=True)
g.note("Kept blocking text \"hello there\": it is still catching spam, so it was renewed", fold=True)
g.note("Kept blocking text \"hello there\": it is still catching spam, so it was renewed", fold=True)
check(len(g.activity) == n0 + 1 and g.activity[0]["n"] == 3 if "n" in g.activity[0] else False, "three identical lines fold into one with a count of 3: %s" % list(g.activity)[:2])
g.note("A different line", fold=True)
check(len(g.activity) == n0 + 2, "a different line is its own entry")
g.activity[1]["ts"] -= 22000
g.note("Kept blocking text \"hello there\": it is still catching spam, so it was renewed", fold=True)
check(len(g.activity) == n0 + 3, "after six hours the same line is shown again")
g.note("plain note"); g.note("plain note")
check(len(g.activity) == n0 + 5, "ordinary notes are never folded")
st = g.status()
check(any(a.get("n", 1) >= 1 for a in st["activity"]) and all("n" in a for a in st["activity"]), "the status carries the count for every log line")
check("activity" in st and st["activity"][-1]["n"] >= 1, "(status activity readable)")
# the page
check("mapGuess" not in UI and "Show best guesses" not in UI and "sgguess" not in UI, "the map has no switch for rough guesses")
check("could not be traced to a place with confidence" in UI and "No spam source is confirmed yet" in UI, "the map says plainly when nothing is confirmed")
check("on file, today included" in UI and "Records older than" in UI and "days kept" not in UI, "the Evidence wording agrees with itself")
check("(and ${h.warnings.length-1} more below)" in UI and 'id="hPill"' in UI, "Health shows its reason beside the badge")
check("@media (min-width:1500px){.wrap{max-width:1240px}}" in UI, "wide screens use more of the width")
check("@media (pointer:coarse)" in UI and "min-height:44px" in UI.split("@media (pointer:coarse)")[1][:300], "touch screens get larger Settings controls")
check("9 in 10 within" in UI and "may not compare with earlier ones" in UI and "released_messages" in UI, "the delay, its method note and the cleared-messages count are shown")
check('$("#mapCopies").parentElement.hidden=!(m.copies||[]).length' in UI, "the copied-names switch is hidden when it has nothing behind it")
print(f"{ok} passed, {fail} failed")
import sys; sys.exit(1 if fail else 0)
