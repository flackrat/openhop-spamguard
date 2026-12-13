# 6.73.1: the table of channels heard is capped, and a full table must never stop a channel you read from being counted.
# Made-up names and messages only.
import os, sys, time, json, logging
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
now = time.time()
def pl(secret, sender, text):
    return bytes.fromhex(enc(sender, text, key=secret))

g = guard(mock(), floodguard=False)
g.CHAN_HEARD_MAX = 40
# a full table: 40 unnamed tags, each heard a few times (some busier than others)
for t in range(40):
    for i in range(2 + t % 5):
        g._chan_note(bytes([t]) + b"\x00" * 30, None, now)
check(len(g.chan_heard) == 40, "table is full: %d" % len(g.chan_heard))
# a channel you add afterwards still gets counted
g.action("add_channel", {"name": "#zzcapchan", "key": ""})
sec = sg.hashtag_secret("#zzcapchan")
p = pl(sec, "Pat Maker", "hello there")
dec = sg.decrypt_group_text(p, g.cfg["channels"])
check(dec is not None, "the new channel's message decrypts")
g._chan_note(p, dec, now)
rows = {r["name"]: r for r in g.channels_heard(now)}
check("#zzcapchan" in rows and rows["#zzcapchan"]["d7"] == 1, "a read channel is counted although the table was full: %s" % rows.get("#zzcapchan"))
check(len(g.chan_heard) <= 40, "and the table did not grow past its limit: %d" % len(g.chan_heard))
un = [e for e in g.chan_heard.values() if not e.get("name")]
check(len(un) == 39, "one quiet unnamed tag made way")
check(min(sum(v[0] for v in e["days"].values()) for e in un) >= 2, "the quietest went first, not a busy one")

# a brand-new unnamed tag does not push out a busier unnamed one
g2 = guard(mock(), floodguard=False); g2.CHAN_HEARD_MAX = 10
for t in range(10):
    for i in range(20): g2._chan_note(bytes([t]) + b"\x00" * 30, None, now)
g2._chan_note(bytes([200]) + b"\x00" * 30, None, now)
check(len(g2.chan_heard) == 10 and not any(e["hash"] == 200 for e in g2.chan_heard.values()), "a new unnamed tag cannot displace busy ones")
# but a tag as quiet as the quietest can
g3 = guard(mock(), floodguard=False); g3.CHAN_HEARD_MAX = 10
for t in range(10): g3._chan_note(bytes([t]) + b"\x00" * 30, None, now)
g3._chan_note(bytes([201]) + b"\x00" * 30, None, now)
check(any(e["hash"] == 201 for e in g3.chan_heard.values()) and len(g3.chan_heard) == 10, "a new tag replaces one that is just as quiet")

# a flood of random tags cannot push out a channel you read
g4 = guard(mock(), floodguard=False); g4.CHAN_HEARD_MAX = 12
g4.action("add_channel", {"name": "#zzcapchan", "key": ""})
p = pl(sec, "Pat Maker", "first"); g4._chan_note(p, sg.decrypt_group_text(p, g4.cfg["channels"]), now)
for t in range(100):
    g4._chan_note(bytes([t]) + b"\x00" * 30, None, now)
check("n:#zzcapchan" in g4.chan_heard, "a flood of unnamed tags does not remove a read channel")
check(sg.SpamGuard.CHAN_HEARD_MAX >= 300, "the real limit is above the 256 possible tags' busy ones")
print(f"{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
