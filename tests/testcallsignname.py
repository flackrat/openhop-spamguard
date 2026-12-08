# 6.66.0: a callsign with a tag, split by a comma or similar ("QZ,Q9XYZ"), is a person's name, not a keyboard-mashed
# throwaway name, so it can become known by talking like anyone else. Mashed names stay mashed. Made-up names only
# (Q-prefixed callsigns are not issued).
import logging, time
from harness import *
logging.disable(logging.WARNING)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
for n in ("QZ,Q9XYZ", "Q9XYZ,QZ", "Q9XYZ;7", "QX:Q0ABC", "QZ.Q9XYZ"):
    check(not sg.noise_name(n), f"{n}: a callsign with a tag is a person's name")
for n in ("KX,7QPLM", "A#B9,C2DX", "ZQ!X7,KP", "C2DX,QQ", "XKQ,PLMWT", "QZ,Q9XYZ!", "QZ#Q9XYZ", "Q9,XY,ZZ"):
    check(sg.noise_name(n), f"{n}: still a mashed name")
check(not sg.noise_name("Q9XYZ/P") and not sg.noise_name("Q9XYZ-7"), "plain callsign names were already fine")
# End to end: such a name becomes known after the usual quiet messages
m = mock(); g = guard(m, floodguard=False, known_min_msgs=3, known_min_minutes=60)
words = ["morning all", "anyone on tonight", "nice weather", "testing new antenna", "good evening"]
for i, w in enumerate(words):
    m.add("QZ,Q9XYZ", f"{w} {i}", ["07"], ago=7200 - i * 1500)
g.last_sync = 0; g.sync_pending = True; g.poll_once()
check(g.is_known("QZ,Q9XYZ"), "a callsign-with-tag name becomes known by talking: %s" % g.known.get("QZ,Q9XYZ"))
m2 = mock(); g2 = guard(m2, floodguard=False, known_min_msgs=3, known_min_minutes=60)
for i, w in enumerate(words):
    m2.add("ZQ!X7,KP", f"{w} {i}", ["07"], ago=7200 - i * 1500)
g2.last_sync = 0; g2.sync_pending = True; g2.poll_once()
check(not g2.is_known("ZQ!X7,KP"), "a mashed name still never becomes known by itself")
print(f"{ok} passed, {fail} failed")
import sys; sys.exit(1 if fail else 0)
