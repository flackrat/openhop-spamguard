# Ordinary accented and non-English names and typographic text are never treated as junk or made-up (6.81.0).
import logging
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
NAMES = ["José Müller", "Zoë K", "Łukasz W", "Ñandú R", "Ольга", "李雷", "Åse B", "Çağlar T", "Dvořák P", "Siân E", "Björn G",
         "Noël D", "Müge S", "Aoife Ó", "Jürgen", "Thérèse", "Søren H", "Ανδρέας", "יעל", "محمد", "José-María"]
TEXTS = ["Café meet-up at 10, bring £5 (or €6) – see you there…", "“Quoted” text with ‘marks’ and an — dash", "½ price at 50% off ™ ©",
         "Straße, Größe, naïve, façade, señor", "Привет, как дела?", "今日は晴れです", "Temp 21°C, wind 5 m/s → NE", "Meeting #12: 18:30, room B2"]
for n in NAMES:
    check(not sg.made_up_name(sg.Event(0, ["A1"], n, "hello", "Public")) if hasattr(sg, "made_up_name") else True, f"not made-up: {n}")
    check(not any(c in n for c in sg.JUNK_NAME_CHARS), f"no junk character in name: {n}")
for tx in TEXTS:
    check(not any(c in tx for c in sg.JUNK_CHARS), f"no junk character in text: {tx[:20]}")
print(f"testlookalike681: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
