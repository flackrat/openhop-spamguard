# 6.70.0: the Experimental lockdown pass. During an AUTOMATIC lockdown a new name that reads like a real person and sent one
# ordinary message is let through for ten minutes. It lifts the lockdown and nothing else: every other hold is checked in
# openHop's own rule engine to still stop a passed name. Off by default; inert when off; ends with the lockdown, on time,
# at its cap, and on a restart. All names and messages are made up.
import sys, logging, time
from harness import *
logging.disable(logging.WARNING)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
class P:
    def __init__(s, text, sender, path, key=None):
        s.payload = bytearray(bytes.fromhex(enc(sender, text, key or sg.PUBLIC_CHANNEL_KEY))); s.transport_codes = [0, 0]; s.p = path
    def get_path_hashes_hex(s): return s.p
    def get_payload_type(s): return 5
    def get_payload(s): return s.payload
def act(m, text, sender, path, key=None):
    return PolicyEngine(m.policy["policy_engine"]).evaluate(P(text, sender, path, key), {"payload_type": 5, "hop_count": len(path),
        "route_type": 1, "local_transmission": False}).action
def sync(g): g.last_sync = 0; g.sync_pending = True; g.poll_once()
def names(m): return [r["name"] for r in m.policy["policy_engine"]["rules"]]
def obj(m): return (m.policy["policy_engine"].get("objects") or {}).get("spamguard") or {}
def start(on=True, source="auto-lockdown"):
    m = mock(); g = guard(m, floodguard=False); g.apply_settings({"mode": "protect", "lockdown_pass": on}); sync(g)
    g._add_block("lockdown", "lockdown", None, "test lockdown", source, ttl=900)
    g.blocks["lockdown"]["created"] -= 900   # so the messages below come after it started
    sync(g)
    return m, g
HELLO = "anyone know when the next meetup is on?"
THANKS = "thanks, see you there"

# 1. Off by default, and with it off nothing about the rules changes
check(sg.DEFAULT_CONFIG["lockdown_pass"] is False, "the lockdown pass is off by default")
meta = [x for x in sg.SETTINGS_META if x["key"] == "lockdown_pass"][0]
check(meta["group"] == "Experimental" and meta["risk"] and meta["help"] and meta["label"], "it is an Experimental setting with a label, help and risk")
m0, g0 = start(on=False)
m0.add("Gary Hall", HELLO, ["6E"], ago=300); sync(g0); sync(g0)
check(not any(n.endswith("lockdown-pass") for n in names(m0)) and "lockdown_pass" not in obj(m0) and not g0.lockdown_pass,
      "off: no pass rule, no pass list, no pass given: %s" % names(m0))
check(act(m0, THANKS, "Gary Hall", ["6E"]) == "drop", "off: the newcomer is still held by the lockdown")

# 2. On: the first message is held, the second gets through, an ordinary newcomer only
m, g = start()
check(act(m, HELLO, "Gary Hall", ["6E"]) == "drop", "on: the first message is still held")
m.add("Gary Hall", HELLO, ["6E"], ago=300); sync(g); sync(g)
check("Gary Hall" in g.lockdown_pass and obj(m).get("lockdown_pass") == ["Gary Hall"], "an ordinary newcomer is passed and the list reaches openHop: %s" % g.lockdown_pass)
check(act(m, THANKS, "Gary Hall", ["6E"]) == "allow", "the passed name's next message gets through the lockdown")
check(act(m, THANKS, "Other Person", ["6E"]) == "drop", "a different newcomer is still held")
order = [n for n in names(m) if "lockdown" in n or "known-people" in n]
check(order == ["spamguard:known-people", "spamguard:lockdown-pass", "spamguard:lockdown (auto lockdown) lockdown"] or
      (order[-1].startswith("spamguard:lockdown (") and order[-2] == "spamguard:lockdown-pass"), "the pass rule sits straight before the lockdown: %s" % order)

# 3. Who does not get a pass
m2, g2 = start()
m2.add("Gary Hall", "Buy cheap watches at http://spam.example.com now", ["6E"], ago=300)
m2.add("xkqzvwpt", HELLO, ["6E"], ago=290)
m2.add("Dave Smith", "free money click www.scam.example", ["2F"], ago=280)
sync(g2); sync(g2)
check(not g2.lockdown_pass, "a link, a made-up name or a link-like name gets no pass: %s" % g2.lockdown_pass)
m3, g3 = start(on=False)
m3.add("Pat Lane", "go to the shop", ["6E"], ago=800); sync(g3); sync(g3)
g3.apply_settings({"lockdown_pass": True}); sync(g3)
m3.add("Pat Lane", "go to the shop", ["6E"], ago=300); sync(g3); sync(g3)
check(not g3.lockdown_pass, "a name repeating itself gets no pass: %s" % g3.lockdown_pass)
m4, g4 = start(source="lockdown")
m4.add("Gary Hall", HELLO, ["6E"], ago=300); sync(g4); sync(g4)
check(not g4.lockdown_pass and not any(n.endswith("lockdown-pass") for n in names(m4)), "a lockdown you started yourself never gives a pass")

# 4. The pass lifts the lockdown and nothing else, checked in openHop's own engine
PH = "Save big on our new miracle gadget for friends, order today"
def passed(g, m, name="Gary Hall", path=["6E"]):
    m.add(name, HELLO, path, ago=300); sync(g); sync(g)
    return name in g.lockdown_pass
# 4a. a text hold from the main list (a campaign or duplicate text)
m5, g5 = start()
g5._add_block(f"text:{PH.lower()}", "text", PH, "campaign text test", "campaign", ttl=3600)
check(passed(g5, m5) and act(m5, PH, "Gary Hall", ["6E"]) == "drop", "a passed name still cannot send a campaign text hold")
# 4b. a text hold of yours (gated, written after the known-people rule)
m6, g6 = start()
g6._add_block(f"text:{PH.lower()}", "text", PH, "your text", "manual", ttl=3600)
sync(g6)
check(passed(g6, m6) and act(m6, PH, "Gary Hall", ["6E"]) == "drop", "a passed name still cannot send a text hold of yours")
# 4c. a link hold
m7, g7 = start()
g7._add_block("links:evil.example", "links", ["evil.example"], "link test", "linkhost", ttl=3600)
sync(g7)
check(passed(g7, m7) and act(m7, "have a look at evil.example today", "Gary Hall", ["6E"]) == "drop", "a passed name still cannot send a held link")
# 4d. a repeater hold that stops anyone passing through it
m8, g8 = start()
g8._add_block("hop:7A", "hop", "7A", "repeater test", "manual", ttl=3600)
sync(g8)
check(passed(g8, m8, path=["6E"]) and act(m8, THANKS, "Gary Hall", ["7A", "6E"]) == "drop" and act(m8, THANKS, "Gary Hall", ["6E"]) == "allow",
      "a passed name still cannot come in through a held repeater, but is let through by another")
# 4e. a route hold
m9, g9 = start()
g9._add_block("route:3B>4C", "route", ["3B", "4C"], "route test", "manual", ttl=3600)
sync(g9)
check(passed(g9, m9, path=["6E"]) and act(m9, THANKS, "Gary Hall", ["3B", "4C", "6E"]) == "drop", "a passed name still cannot use a held route")
# 4f. and the rules above the pass in the list are every one of those holds
rn = names(m9)
i_pass = max(i for i, n in enumerate(rn) if n.endswith("lockdown-pass"))
check(all(not (n.startswith("spamguard:") and "lockdown" not in n and "known-people" not in n) or i < i_pass for i, n in enumerate(rn)),
      "no other SpamGuard hold is listed after the pass rule: %s" % rn)

# 5. It ends: after ten minutes, with the lockdown, at the cap, and on a restart
m10, g10 = start()
check(passed(g10, m10), "setup: passed")
t0 = g10.lockdown_pass["Gary Hall"]
g10._lockdown_pass_tick(t0 + 599); check("Gary Hall" in g10.lockdown_pass, "still passed at 9 minutes 59")
check(g10._lockdown_pass_tick(t0 + 601) and not g10.lockdown_pass, "the pass ends after ten minutes")
m11, g11 = start()
passed(g11, m11)
g11.blocks.pop("lockdown"); g11._expire_blocks(time.time()); sync(g11)
check(not g11.lockdown_pass and not any(n.endswith("lockdown-pass") for n in names(m11)) and "lockdown_pass" not in obj(m11),
      "the lockdown ends: passes and the pass rule are gone: %s" % names(m11))
m12, g12 = start()
for i in range(30):
    m12.add(f"Newcomer Person{chr(97 + i % 26)}{i}", "hello from %d, anyone about today" % i, ["6E"], ago=300 - i)
sync(g12); sync(g12)
check(len(g12.lockdown_pass) <= sg.SpamGuard.LOCKDOWN_PASS_CAP and g12.lockdown_pass_total <= sg.SpamGuard.LOCKDOWN_PASS_CAP, "no more than the cap at once: %d" % len(g12.lockdown_pass))
g13 = guard(mock(), floodguard=False)
check(g13.lockdown_pass == {} and "lockdown_pass" not in str(g12._build_state() if hasattr(g12, "_build_state") else ""), "a fresh start has no passes")
check("lockdown_pass" not in open(sg.__file__).read().split("def _save_state")[1].split("def ")[0], "the pass list is not part of the saved state")

# 6. A passed name that then sends something another hold catches loses the pass at once, and its ordinary messages count towards being known
m14, g14 = start()
passed(g14, m14)
g14._add_block(f"text:{PH.lower()}", "text", PH, "campaign text test", "campaign", ttl=3600)
for _b in g14.blocks.values(): _b["created"] -= 900
m14.add("Gary Hall", PH, ["6E"], ago=200); sync(g14); sync(g14)
check("Gary Hall" not in g14.lockdown_pass, "a passed name that sends a held text loses the pass: %s" % g14.lockdown_pass)
m16, g16 = start()
passed(g16, m16)
m16.add("Gary Hall", THANKS, ["6E"], ago=250); sync(g16); sync(g16)
check(g16.known.get("Gary Hall") is not None and g16.known["Gary Hall"][2] >= 1, "a passed name's ordinary message counts towards becoming known: %s" % g16.known.get("Gary Hall"))

# 7. Fail closed: no list, no pass
m15, g15 = start()
passed(g15, m15)
m15.policy["policy_engine"]["objects"]["spamguard"]["lockdown_pass"] = []
check(act(m15, THANKS, "Gary Hall", ["6E"]) == "drop", "an empty or missing list passes no one")
del m15.policy["policy_engine"]["objects"]["spamguard"]["lockdown_pass"]
check(act(m15, THANKS, "Gary Hall", ["6E"]) == "drop", "a missing list passes no one")

print(f"{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
