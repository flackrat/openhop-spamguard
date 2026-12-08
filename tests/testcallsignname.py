# 6.66.0: with "Treat a callsign with a tag as a person's name" on (off by default, because spammers can make up
# names in that shape), a callsign with a tag split by a comma or similar ("QZ,Q9XYZ") is a person's name, not a
# keyboard-mashed one, so it can become known by talking. Mashed names stay mashed either way. Made-up names only
# (Q-prefixed callsigns are not issued).
import logging, time
from harness import *
logging.disable(logging.WARNING)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
check(sg.DEFAULT_CONFIG["callsign_names"] is False, "off by default")
check(sg.noise_name("QZ,Q9XYZ"), "off: a callsign with a comma tag still counts as mashed, as before")
for n in ("QZ,Q9XYZ", "Q9XYZ,QZ", "Q9XYZ;7", "QX:Q0ABC", "QZ.Q9XYZ"):
    check(not sg.noise_name(n, True), f"on: {n}: a callsign with a tag is a person's name")
for n in ("KX,7QPLM", "A#B9,C2DX", "ZQ!X7,KP", "C2DX,QQ", "XKQ,PLMWT", "QZ,Q9XYZ!", "QZ#Q9XYZ", "Q9,XY,ZZ"):
    check(sg.noise_name(n, True), f"on: {n}: still a mashed name")
check(not sg.noise_name("Q9XYZ/P") and not sg.noise_name("Q9XYZ-7"), "plain callsign names were already fine")
words = ["morning all", "anyone on tonight", "nice weather", "testing new antenna", "good evening"]
def talk(name, on):
    m = mock(); g = guard(m, floodguard=False, known_min_msgs=3, known_min_minutes=60, callsign_names=on)
    for i, w in enumerate(words):
        m.add(name, f"{w} {i}", ["07"], ago=7200 - i * 1500)
    g.last_sync = 0; g.sync_pending = True; g.poll_once()
    return g
check(talk("QZ,Q9XYZ", True).is_known("QZ,Q9XYZ"), "on: a callsign-with-tag name becomes known by talking")
check(not talk("QZ,Q9XYZ", False).is_known("QZ,Q9XYZ"), "off: it doesn't (trust the name instead)")
check(not talk("ZQ!X7,KP", True).is_known("ZQ!X7,KP"), "a mashed name still never becomes known by itself")
check(any(m["key"] == "callsign_names" and m["group"] == "Sender names" for m in sg.SETTINGS_META), "a setting under Sender names")
print(f"{ok} passed, {fail} failed")
import sys; sys.exit(1 if fail else 0)
