# 6.66.0 assurance: the labelled examples from the week of 2 to 8 December, rebuilt from made-up names, texts and
# routes (the real ones stay outside the repo; replay.py runs the real log). Three shapes:
#  1. A known local person held as a copied name, then arriving through the same first repeater by a short route:
#     with "Spare short routes when holding a copied name" on, she gets through; off, she is held. Her far copy is
#     held either way. (The two known people held on 2 and 4 December.)
#  2. A fake-bot campaign: five new names, each reworded, mock error messages. Counted per name: how many posts
#     leaked before the hold, so a change that makes it worse fails. The first posts of each new name do leak: that is
#     recorded here, not hidden.
#  3. A callsign-style name marked fine: once trusted, it counts as known.
import logging
from harness import *
logging.disable(logging.WARNING)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
class P:
    def __init__(s, text, sender, path):
        s.payload = bytearray(bytes.fromhex(enc(sender, text, sg.PUBLIC_CHANNEL_KEY))); s.transport_codes = [0, 0]; s.p = path
    def get_path_hashes_hex(s): return s.p
    def get_payload_type(s): return 5
    def get_payload(s): return s.payload
def act(m, text, sender, path):
    return PolicyEngine(m.policy["policy_engine"]).evaluate(P(text, sender, path), {"payload_type": 5, "hop_count": len(path),
        "route_type": 1, "local_transmission": False}).action
def sync(g): g.last_sync = 0; g.sync_pending = True; g.poll_once()
words = ["morning", "weather", "antenna", "coffee", "radio", "garden", "football", "traffic", "lunch", "repeater", "solar"]
TAIL = ["82", "A6", "5D", "C1", "3C", "79", "26", "07"]

# 1. the copied-name hold and the short route
def shape1(floor_on):
    m = mock(); g = guard(m, floodguard=False, known_min_msgs=3, known_min_minutes=60, spoof_watch=True, copy_far_only=floor_on)
    for i in range(8):
        m.add("Ann Hill", f"{words[i]} {words[(i*3)%11]} chat {i}", ["07"] if i % 3 else ["07", "3B"], ago=6600 - i * 700)
    g.apply_settings({"mode": "protect"}); sync(g)
    m.add("Ann Hill", "hello", ["F1"] + TAIL, ago=0); sync(g)
    far = act(m, "copy far again", "Ann Hill", ["F1"] + TAIL)
    short = act(m, "evening all", "Ann Hill", ["F1", "5B", "07"])
    usual = act(m, "evening all", "Ann Hill", ["07"])
    return far, short, usual
far, short, usual = shape1(True)
check((far, short, usual) == ("drop", "allow", "allow"), "floor on: far copy held, her short route and her usual way pass: %s" % ((far, short, usual),))
far, short, usual = shape1(False)
check((far, short, usual) == ("drop", "drop", "allow"), "floor off: her short route through that repeater is held too (why the setting exists): %s" % ((far, short, usual),))

# 2. the fake-bot campaign: five new names, each repeating its own wordings, over about two hours
def shape2(suffix, **cfg):
    m = mock(); g = guard(m, floodguard=False, known_min_msgs=3, known_min_minutes=60, **cfg)
    for i in range(8):
        m.add("Ann Hill", f"{words[i]} {words[(i*3)%11]} chat {i}", ["07"], ago=6600 - i * 700)
    g.apply_settings({"mode": "protect"}); sync(g)
    names = ["Rex Fault", "Unit Seven", "Node Wobble", "Echo Fail", "Beep Boop"]
    variants = ["bot battery error, please recharge now", "BOT MALFUNCTION: reboot required now", "battery low error 17, bot shutting down",
                "malfunction in bot core, send help now", "error: bot battery at 2 percent, help", "bot error, cannot continue, battery low"]
    leaks = {n: 0 for n in names}; sent = {n: 0 for n in names}
    for k in range(60):
        n = names[k % 5]; text = variants[(names.index(n) + (k // 15)) % len(variants)] + (f" {k}" if suffix else "")
        path = [["6A", "9C", "B1", "E4", "D2"][k % 5], "2F", "3C", "07"][: 2 + k % 3]
        a = act(m, text, n, path); sent[n] += 1; leaks[n] += a != "drop"
        m.add(n, text, path, ago=0); sync(g)
    return leaks, sent
leaks, sent = shape2(False)
print("fake-bot campaign, same wording repeated, leaked per name:", leaks, "of", sent)
check(all(v >= 10 for v in sent.values()), "every name posted a dozen times")
check(all(0 < v <= 6 for v in leaks.values()), "each new name gets its first few posts out and is then held (as seen in the real week): %s" % leaks)
leaks2, sent2 = shape2(True)
leaks3, _ = shape2(True, repeat_discount=True)
print("same, but a changing number on the end of every post, leaked:", sum(leaks2.values()), "of", sum(sent2.values()),
      "; with the Experimental repeat discount on:", sum(leaks3.values()))
check(sum(leaks3.values()) <= sum(leaks2.values()), "the Experimental repeat discount never makes the number-on-the-end trick worse")
# 6.67.0: with the discount on, a changing number on the end gets no further than the same wording repeated plainly
check(sum(leaks3.values()) <= sum(leaks.values()), "with the discount on, a changing number on the end leaks no more than plain repeats: %d vs %d" % (sum(leaks3.values()), sum(leaks.values())))

# 3. a callsign-style person marked fine
m = mock(); g = guard(m, floodguard=False); g.apply_settings({"mode": "protect"})
r = g.give_verdict({"verdict": "not_spam", "sender": "ZQ!X7,KP", "text": "evening all", "path": ["07"], "packet": "c1",
                    "channel": "Public", "status": "held", "matched": "blk1", "trust": "none", "confirm": True})
check(not g.is_known("ZQ!X7,KP"), "marked fine alone, the name still can't become known")
g.give_verdict({"verdict": "not_spam", "sender": "ZQ!X7,KP", "text": "evening all", "path": ["07"], "packet": "c1",
                "channel": "Public", "status": "trust", "trust": "everywhere", "confirm": True})
check(g.is_known("ZQ!X7,KP") or "ZQ!X7,KP" in g.allow_senders, "once trusted it is let through like a known person")
print(f"{ok} passed, {fail} failed")
import sys; sys.exit(1 if fail else 0)
