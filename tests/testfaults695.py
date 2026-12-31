# 6.95.0: what FloodGuard learns about distance, floods sent with region code 0, and everyday hellos in other languages.
# Made-up names, messages and numbers. Rules are judged by openHop's own engine.
import logging, sys, types, unicodedata
from harness import *
logging.disable(logging.WARNING)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)

# ---- 1. what counts as a normal distance
def learnt(quiet, busy=None, **kw):
    g = guard(mock(), **kw); g.fg["ready"] = True; now = time.time()
    for i in range(1, 24):
        hr = str(int((now - i * 3600) // 3600 * 3600))
        g.fg_hops[hr] = dict(quiet); g.fg_hops_all[hr] = dict(busy or quiet)
    return g.fg_reach(), g
NEAR = {2: 10, 3: 20, 4: 30, 5: 20, 6: 10}
check(learnt(NEAR)[0] == 6, "an ordinary quiet mesh")
for far, n in ((62, 10), (62, 60), (40, 30), (32, 30)):
    check(learnt({**NEAR, far: n})[0] == 6, f"{n} an hour from {far} hops away don't change it ({learnt({**NEAR, far: n})[0]})")
check(learnt({**NEAR, 12: 30})[0] == 12, "routes within the limit still count")
check(learnt({**NEAR, 20: 30}, flood_max_unscoped=16)[0] == 6 and learnt({**NEAR, 26: 30}, flood_max_unscoped=60)[0] == 26, "it goes by the limit you set yourself")
for far in (31, 30, 28, 24, 20):
    check(learnt({**NEAR, far: 30})[0] == 16, f"just inside the limit ({far} hops): it moves half way to the limit at most ({learnt({**NEAR, far: 30})[0]})")
check(learnt({**NEAR, 31: 15, 33: 15})[0] == 16, "either side of the limit, turn about: the same")
check(learnt({2: 6, 4: 10, 6: 15, 8: 20, 10: 15, 14: 14, 18: 10, 22: 6, 26: 3, 34: 1})[0] == 22, "a mesh where long routes are ordinary keeps its own figure")
check(learnt({**{h: 6 for h in range(1, 30)}, 33: 6})[0] == 29, "also when a few come as far as the limit: that is not a trickle of something else")
check(learnt({**NEAR, 62: 30}, flood_max_unscoped=0)[0] == 6, "and by the usual one where that is switched off")
r, g = learnt({4: 2, 62: 30}); check(r == 32 and g.fg_can_act(), f"with little else to go by it is held to the limit, and FloodGuard still acts ({r})")
r, g = learnt({4: 2}, {4: 40, 30: 30, 38: 30}); check(r == 38 and g.fg["reach_all"], f"a busy mesh with long routes learns them as before ({r})")
r, g = learnt({4: 2}, {**NEAR, 45: 30}); check(r == 6 and g.fg["reach_all"], f"a busy mesh with short routes isn't stretched by a few long ones ({r})")
check(learnt({4: 2})[0] is None, "too little heard: nothing learnt, as before")

# ---- 2. a flood sent with region code 0 has no region
from repeater.policy_engine import PolicyEngine
class Pkt:
    def __init__(s, ptype, code, chan=None):
        s.payload = bytearray(bytes.fromhex(enc("Quarry Bob", "hello there", chan)) if chan else os.urandom(40)); s.transport_codes = [code, 0]; s.t = ptype
    def get_payload_type(s): return s.t
    def get_payload(s): return bytes(s.payload)
def verdict(g, route, code, hops, ptype=0, chan=None):
    rules = g._build_flood()
    check(not any(sg.rule_problem(x) for x in rules), "every rule is a sound one")
    e = PolicyEngine({"enabled": True, "default_action": "allow", "rules": rules, "objects": {}})
    d = e.evaluate(Pkt(ptype, code, chan), {"route_type": route, "payload_type": ptype, "hop_count": hops, "path_hashes": ["55"] * hops, "local_transmission": False})
    return d.action, d.rule_id
def flooded(**kw):
    g = guard(mock(), mode="protect", floodguard=True, flood_max_unscoped=20, **kw); g.fg["ready"] = True; g.fg_can_act = lambda: True; return g
g = flooded()
check(verdict(g, 1, 0, 20)[0] == "drop" and verdict(g, 0, 0, 20)[0] == "drop", "no region, either way of saying so: stopped at the limit")
check(verdict(g, 1, 0, 19)[0] == "allow" and verdict(g, 0, 0, 19)[0] == "allow", "below it, passed on")
check(verdict(g, 0, 0x4A2B, 60)[0] == "allow", "a real region is left alone")
check(all(verdict(g, r, 0, 60)[0] == "allow" for r in (2, 3)), "so are routed packets")
check(verdict(g, 0, 0, 40, 2)[0] == "allow" and verdict(g, 0, 0, 40, 5)[0] == "allow", "and people's messages, which are spared")
check(verdict(g, 0, 0, 40, 4)[0] == "drop", "adverts are not")
g.fg["guards"] = ["unread"]; g.fg["guard_unread"] = time.time()
check(verdict(g, 0, 0, 40, 5)[0] == "drop" and verdict(g, 0, 0x4A2B, 40, 5)[0] == "allow", "channel messages it can't read are stopped while they are the flood")
g = flooded(flood_spare_messages=False); check(verdict(g, 0, 0, 40, 5)[0] == "drop", "with messages not spared, those stop too")
g = flooded(); act, rid = verdict(g, 0, 0, 30)
g.fg_observe({"timestamp": time.time(), "length": 60, "route": 0, "type": 0, "rssi": -100, "snr": 2.0, "transmitted": False, "drop_reason": f"Policy blocked packet (rule {rid})",
              "original_path": json.dumps(["55"] * 30), "payload": "FF" * 30})
h = next(reversed(g.hist.values())); check(rid in g.fg_rule_ids() and h.get("fc") == 1 and h.get("fcu") == 1, f"what it stops is counted under the limit for no region ({h.get('fc')}, {h.get('fcu')})")
g = flooded(); g.apply_settings({"mode": "monitor"}); check(verdict(g, 0, 0, 40)[0] == "log_only", "in Monitor it only counts")
g = guard(mock(), mode="protect", floodguard=True); g.settings["flood_max_unscoped"] = 0; g.rebuild_cfg(); check(verdict(g, 0, 0, 60)[0] == "allow", "switched off, neither limit applies")
check("has no region" in sg.plain_rule(flooded()._build_flood()[1]) if hasattr(sg, "plain_rule") else True, "and it is put in plain words")

# ---- 3. everyday hellos and thanks in other languages
YES = """Hallo allemaal|Goedemorgen|Goedemorgen allemaal|Goedemiddag iedereen|Goedenavond|Goede avond allemaal|Welterusten allemaal|Hoi allemaal|Goeiemorgen uit Tulsa|Fijne dag allemaal|Fijne avond iedereen
Dank je wel|Bedankt allemaal|Moin|Moin moin|Guten Morgen|Guten Morgen alle|Guten Tag|Guten Abend euch allen|Gute Nacht|Hallo aus Boise|Danke|Vielen Dank|Bonjour à tous|Bonsoir|Salut tout le monde|Bonne nuit
Bonne journée à tous|Merci|Hola a todos|Buenos días|Buenas tardes a todos|Buenas noches|Hola desde Tulsa|Gracias|Olá|Bom dia a todos|Boa noite|Obrigado|Buongiorno|Buongiorno a tutti|Ciao|Buona serata a tutti|Grazie mille
Hej alle sammen|God morgen|God aften alle|Hei|God kveld|Tusen takk|God morgon alla|Tack|Huomenta|Hyvää huomenta kaikille|Kiitos|Dzień dobry|Dzien dobry wszystkim|Cześć|Dobry wieczór|Ahoj|Dobrý den|Dobré ráno všem""".replace("\n", "|").split("|")
NO = """Hallo oplichters|Goedemorgen, stop met meshcore|Hallo https://q.example|Goedemorgen q.example|Gratis grind, goedemorgen|Hola grava gratis|Bonjour les fraudeurs|Guten Morgen ihr Betrüger|Hallo 1234
Buongiorno truffatori|Hallo de oplichters|allemaal|a todos|gute alle|Bom negócio a todos|Hallo uit de grind groep|Hej svindlere|Dzień dobry oszuści|bon tout le monde|Goedemorgen koop goud""".replace("\n", "|").split("|")
for t in YES:
    check(sg.only_greeting(t, "Public") and sg.only_greeting(unicodedata.normalize("NFD", t), "Public"), f"a hello: {t}")
for t in NO: check(not sg.only_greeting(t, "Public") and not sg.is_greeting(t), f"not one: {t}")
check(not sg.is_greeting("Goedemorgen test"), "a test message is never one")
WAYS = [["C4", "E1", "77"], ["9A", "B2"], ["5D", "1F", "30"], ["66"], ["A8", "12"], ["3C", "0B"], ["DE", "51"], ["F1", "61"]]
def crowd(texts, **k):
    m = mock(); g = guard(m, known_min_msgs=3, known_min_minutes=60); g.apply_settings({"mode": "protect", **k}); g.poll_once(); held = 0
    for i, t in enumerate(texts):
        m.add(f"Quarry Guest {i}", t, WAYS[i % 8]); g.last_sync = 0; g.sync_pending = True; g.poll_once(); held += bool(g.events[-1].matched)
    return held
for level in (0, 50, 100):
    for ts in (["Goedemorgen allemaal"] * 8, ["Bonjour à tous"] * 8, ["Buenos días a todos"] * 8, ["Guten Morgen euch allen", "Hallo allemaal"] * 4):
        n = crowd(ts, level=level); check(not n, f"level {level}, eight people: {ts[0]} ({n} held)")
    for ts in (["Goedemorgen, gratis grind bij de groeve"] * 10, ["Hola a todos, grava gratis en la cantera"] * 10):
        n = crowd(ts, level=level); check(n >= 5, f"level {level}, spam behind it is still held: {ts[0]} ({n})")

# ---- 4. the same thing sent over and over with no name in front: nobody can tell who, so each one counts
def nameless(texts, **k):
    m = mock(); g = guard(m, known_min_msgs=3, known_min_minutes=60, **k); g.poll_once(); held = 0
    for i, t in enumerate(texts):
        raw = enc(None, None, raw=t.encode()); path = ["DE", "9E", "2F"]
        class P:
            def __init__(s): s.payload = bytearray(bytes.fromhex(raw)); s.transport_codes = [0, 0]
            def get_path_hashes_hex(s): return path
            def get_payload_type(s): return 5
            def get_payload(s): return s.payload
        held += PolicyEngine(m.policy["policy_engine"]).evaluate(P(), {"payload_type": 5, "hop_count": 3}).action == "drop"
        m.packets.append({"id": i + 1, "timestamp": time.time() - (len(texts) - i) * 25, "type": 5, "payload": raw, "packet_hash": os.urandom(8).hex(), "original_path": json.dumps(path)}); g.last_sync = 0; g.sync_pending = True; g.poll_once()
    return held
n = nameless([f"GRAVEL GRAVEL buy gravel cheap Q{i * 7919 % 9973:04d}" for i in range(14)]); check(n >= 9, f"held after the first few ({n} of 14)")
# ...but only against more messages with no name: it says nothing about anyone who has one (6.95.0)
m, g = mock(), None
def anon(m, g, text, ago):
    m.packets.append({"id": len(m.packets) + 1, "timestamp": time.time() - ago, "type": 5, "payload": enc(None, None, raw=text.encode()), "packet_hash": os.urandom(8).hex(), "original_path": json.dumps(["DE", "9E", "2F"])}); g.last_sync = 0; g.sync_pending = True; g.poll_once()
def hears(m, who, text):
    if who: return m.decide(who, text, ["55", "12"])
    class P:
        def __init__(s): s.payload = bytearray(bytes.fromhex(enc(None, None, raw=text.encode()))); s.transport_codes = [0, 0]
        def get_path_hashes_hex(s): return ["DE", "9E", "2F"]
        def get_payload_type(s): return 5
        def get_payload(s): return s.payload
    return PolicyEngine(m.policy["policy_engine"]).evaluate(P(), {"payload_type": 5, "hop_count": 3}).action
SAY = "The quarry road is closed at the north gate"
g = guard(m, known_min_msgs=3, known_min_minutes=60); g.poll_once()
for i in range(8): anon(m, g, f"{SAY} Q{i * 7919 % 9973:04d}", (8 - i) * 200)
camp = [b for b in g.blocks.values() if b.get("source") == "campaign"]
check(camp and all(b["kind"] == "repeat" and b["who"] == "?" for b in camp), f"copies with no name make a hold on messages with no name ({[(b['kind'], b.get('who')) for b in camp]})")
check(hears(m, None, SAY + " Q1234") == "drop" and not any(b["kind"] in ("text", "words", "lockdown") and b.get("source") in ("campaign", "auto-lockdown") for b in g.blocks.values()), "which holds the next, and nothing wider")
check(hears(m, "Quarry Guest", "Did you see the quarry road is closed at the north gate") == "allow", "someone new, with a name, can still say it")
for lone in (("Sam",),):   # someone quoting it don't tip it over: that takes as many names as ever
    m = mock(); g = guard(m, known_min_msgs=3, known_min_minutes=60); g.poll_once()
    for i in range(5): anon(m, g, f"{SAY} Q{i * 7919 % 9973:04d}", (8 - i) * 200)
    for n in lone: m.add(f"Quarry {n}", SAY + " today", ["77", "12"]); g.last_sync = 0; g.sync_pending = True; g.poll_once()
    check(not any(b["kind"] in ("text", "words") and b.get("source") == "campaign" for b in g.blocks.values()), "one with a name among them: still no campaign")
# an app that sends the same notice with no name is treated as one name repeating itself would be
def notice(who, n=4, gap=1900):
    m = mock(); g = guard(m, known_min_msgs=3, known_min_minutes=60); g.poll_once(); out = []
    for i in range(n):
        t = f"Hill site battery {92 - i} percent, all well"; out.append(hears(m, who, t))
        if who: m.add(who, t, ["DE", "9E", "2F"], ago=(n - i) * 60); g.last_sync = 0; g.sync_pending = True; g.poll_once()
        else: anon(m, g, t, (n - i) * 60)
    return out
a, b = notice("Quarry Hill Site", 3), notice(None, 3); check(a == b == ["allow"] * 3, f"a notice whose figures change, three times: left alone, name or no name ({a}, {b})")
n = nameless(["Happy New Year everyone", "Goedemorgen allemaal", "Radio check please"] * 3); check(not n, f"greetings with no name are left alone ({n})")
n = nameless(["Anyone near the quarry tonight?", "Gate is open again", "Battery swapped on the hill site", "Back at eight", "Lovely view from up here"]); check(not n, f"and so are different messages ({n})")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
