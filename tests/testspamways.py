# Experimental: holding a way in that spam keeps using, holding unknown names that send like a program, holding copies of
# people's messages sent again under their name, allowing the letters in names it knows, ending a new-names hold sooner, and limiting unreadable channel messages only when they are
# a lot. Every name, message, route and number is made up. The rules are judged by openHop's own engine.
import sys, logging, random
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
SOUP = "~|{}^`"
LOG = {"evidence_log": True, "evidence_dir": os.path.join(TMP, "ev")}
def did(g, key):
    return {x["did"] for x in getattr(g, "_seen_ev", []) if x.get("type") == "experimental" and x["setting"] == key}
def setup(**kw):
    m = mock(); g = guard(m, floodguard=False, known_min_msgs=5, known_min_minutes=60, symbol_junk=True, **LOG, **kw); now = time.time()
    g._seen_ev = []; g.ev = g._seen_ev.append
    for i in range(20): g.known[f"Regular {i}"] = [now - 12 * 86400, now - 3600, 40]
    go(g); g.blocks["junk:symbols"]["created"] = now - 90000   # in place long before the messages below
    return m, g
def go(g): g.poll_once(); g.last_sync = 0; g.sync_pending = True; g.poll_once()
NEW = ("spam_ways", "auto_senders", "copied_lines", "known_letters", "newnames_end_sooner", "unread_amount")
check(all(sg.DEFAULT_CONFIG[k] in (False, "off") and sg.META_BY_KEY[k]["group"] == "Experimental" for k in NEW), "all off by default, and Experimental")

# ---- 1. a way in that spam keeps using
WAY = ["A7", "3D", "91"]
def ways(mode, n=6, names=None, extra=(), path=WAY, **kw):
    m, g = setup(spam_ways=mode, **kw)
    for i in range(n): m.add(names[i % len(names)] if names else f"Quarry {i}", f"gravel {i} {SOUP}{i}", path, ago=4000 - i * 400)
    for who, text, p, ago in extra: m.add(who, text, p, ago=ago)
    go(g); return m, g
m, g = ways("on")
b = g.blocks.get("way:A7>3D") or {}
check(b.get("kind") == "route" and b.get("source") == "spamway" and b.get("only_channel") == "Public" and 80000 < b["expires"] - time.time() <= 86400, f"held for a day ({list(g.blocks)})")
D = lambda m, who, path, text="hello from the lake", key=sg.PUBLIC_CHANNEL_KEY: m.decide(who, text, path, key)
check(D(m, "Somebody New", WAY) == "drop" and D(m, "Somebody New", ["A7", "3D"]) == "drop", "a new name coming in that way is held")
check(D(m, "Regular 3", WAY) == "allow", "someone it knows is not")
check(D(m, "Somebody New", ["A7", "55", "3D"]) == "allow" and D(m, "Somebody New", ["3D", "A7"]) == "allow" and D(m, "Somebody New", ["A7"]) == "allow", "nor is any other way in")
check(D(m, "Somebody New", WAY, key=sg.hashtag_secret("#quarry")) == "allow", "nor any other channel")
check("held a way in that spam kept using" in did(g, "spam_ways"), "counted as an experiment")
check(g._backed_by("way:A7>3D", b).keys() == {"spamway"}, "it rests on its own setting")
g.apply_settings({"spam_ways": "off"}); go(g)
check("way:A7>3D" not in g.blocks and D(m, "Somebody New", WAY) == "allow", "switched off, the hold goes at once")
for why, kw in (("four spam messages", {"n": 4}), ("one name only", {"names": ["Quarry A"]})):
    check(not any(k.startswith("way:") for k in ways("on", **kw)[1].blocks), f"{why}: not enough")
check(not any(k.startswith("way:") for k in ways("on", extra=[(f"Visitor {i}", f"nice sunrise over the ridge {i}", WAY, 3900 - i * 300) for i in range(3)])[1].blocks), "strangers' ordinary messages use it too: not held")
check(any(k.startswith("way:") for k in ways("on", extra=[(f"Regular {i % 2}", f"nice sunrise over the ridge {i}", WAY, 3900 - i * 300) for i in range(8)])[1].blocks), "messages from people it knows say nothing about strangers")
m, g = ways("on", extra=[(f"Regular {i}", t, WAY, 3000 - i * 100) for i, t in enumerate(("clear skies tonight", "anyone up the ridge today", "kettle on, back in five"))])
check(not any(k.startswith("way:") for k in g.blocks), "three people it knows live that way: not held")
m, g = setup(spam_ways="on"); g.allow_hops.add("A7")
for i in range(6): m.add(f"Quarry {i}", f"gravel {i} {SOUP}{i}", WAY, ago=4000 - i * 400)
go(g); check(not any(k.startswith("way:") for k in g.blocks), "a repeater you allowed is never held")
m, g = ways("on"); g.action("unblock", {"key": "way:A7>3D"}); m.add("Quarry 9", f"gravel 9 {SOUP}", WAY); go(g)
check("way:A7>3D" not in g.blocks, "one you removed is not put back")
m, g = ways("on"); at = g.blocks["way:A7>3D"]["expires"]
for i in range(6): m.add(f"Drifter {i}", f"wind picking up on the mesa {i}", WAY)
go(g); check(g.blocks["way:A7>3D"]["expires"] == at and sum(1 for r in g.ways_in["A7"] if r[2]) == 6, "what the hold itself catches is not evidence for keeping it")
m, g = ways("watch")
check(not any(k.startswith("way:") for k in g.blocks) and "saw a way in that spam kept using (watch)" in did(g, "spam_ways") and D(m, "Somebody New", WAY) == "allow", "watch only: noted, nothing held")
m, g = setup(spam_ways="on")
for i in range(260): m.add(f"Quarry {i}", f"gravel {i} {SOUP}{i}", [f"{0xA0 + i % 26:02X}", f"{0x30 + i % 26:02X}", "91"], ago=4000 - i * 10)
go(g); check(sum(k.startswith("way:") for k in g.blocks) == g.WAYS_HOLDS_MAX, "at most twenty of these holds at once")
m, g = ways("off"); check(not g.ways_in and not any(k.startswith("way:") for k in g.blocks), "off: nothing kept, nothing held")
# across a restart
m, g = ways("on", n=4); save_now(g); h = sg.SpamGuard(dict(g.file_cfg)); h.VERIFY_ADVERTS = False
check([len(w) for w in h.ways_in.values()] == [4], "a restart keeps the day's count")
g.reset_all(); check(not g.ways_in and not g.send_times, "starting again clears it")
bad = json.loads(json.dumps(read_state(g.cfg["state_file"]))); bad["ways_in"] = {"A7": [None, [1], ["x", "3D", 1, 0, "Q"], [time.time() + 9e6, "3D", 1, 0, "Q"]], "B1": None}; bad["send_times"] = [None, [1, 2], ["Q", "Public", ["x", None, time.time() - 9e6]]]
write_state(g.cfg["state_file"], bad); h = sg.SpamGuard(dict(g.file_cfg)); check(not h.ways_in and not h.send_times, "damaged or impossible saved values are left out")

# ---- 2. unknown names that send like a program
WORDS = ("the lake is calm", "seen the new trail map", "my tomatoes are late", "coffee is on", "who has a spare antenna", "the canyon road is shut", "early start tomorrow",
         "two geese on the pond", "painting the shed", "that storm missed us", "looking for a used mast", "long day at the orchard", "bus was on time", "new boots hurt")
def sends(gaps, mode="on", who="Mesa Post", chan=None, known=0, trust=False, botsafe=False, first=700):
    m, g = setup(auto_senders=mode, hashtag_channels=[chan] if chan else []); key = sg.hashtag_secret(chan) if chan else sg.PUBLIC_CHANNEL_KEY
    if botsafe: g.botsafe_channels.add(chan)
    if known: g.known[who] = [time.time() - 20 * 86400, time.time() - 3600, known]
    if trust: g.allow_senders.add(who)
    t = [0.0]
    for x in gaps: t.append(t[-1] + x)
    held = None
    for i, x in enumerate(t):
        m.add(who, f"{WORDS[i % len(WORDS)]} {i // len(WORDS) or ''}", ["55", "3D"], ago=t[-1] - x + first, key=key)
    go(g); return m, g
T = lambda g: [k for k in g.blocks if k.startswith("timer:")]
m, g = sends([481, 482, 480.5, 482, 481])
check(len(T(g)) == 1 and g.blocks[T(g)[0]]["value"] == "Mesa Post" and g.blocks[T(g)[0]]["source"] == "timer", f"a regular sender with different words each time is held ({list(g.blocks)})")
check(D(m, "Mesa Post", ["12", "34"]) == "drop" and D(m, "Mesa Host", ["12", "34"]) == "allow", "that name only")
check(D(m, "Mesa Post", ["12"], key=sg.hashtag_secret("#quarry")) == "allow", "on that channel only")
check(5.5 * 3600 < g.blocks[T(g)[0]]["expires"] - time.time() <= 6 * 3600, "for six hours")
b = g.blocks[T(g)[0]]; b["expires"] -= 3 * 3600; was = b["expires"]; m.add("Mesa Post", "still here", ["55", "3D"]); m.packets[-1]["timestamp"] = m.packets[-2]["timestamp"] + 481; go(g)
check(b["expires"] > was + 2.5 * 3600, "and for longer while it goes on")
g.apply_settings({"auto_senders": "off"}); go(g); check(not T(g) and D(m, "Mesa Post", ["12"]) == "allow", "switched off, it goes at once")
check(T(sends([481, 963, 480, 1444, 481])[1]), "sends that were never heard don't hide it")
check(T(sends([200, 900, 340, 61, 700, 605, 604, 606, 605])[1]) and T(sends([481] * 8 + [661, 660, 662, 661])[1]), "nor does starting it later, or changing the interval")
check(not T(sends([481, 482, 481])[1]), "four messages are too few to say")
check(not T(sends([300, 650, 480, 900, 210, 1500, 420, 770, 365, 1210])[1]), "ordinary chat is not held")
check(not T(sends([60, 95, 70, 120, 64, 88, 61, 130, 75])[1]), "nor is a quick back and forth")
rnd2 = random.Random(5); g0 = setup(auto_senders="on")[1]
hits = 0
for _ in range(1500):
    t = [0.0]
    for _i in range(12): t.append(t[-1] + rnd2.expovariate(1 / 600) + 20)
    hits += g0._send_period(t) is not None
check(hits <= 2, f"1,500 people sending at random: {hits} look like a program")
check(not T(sends([481] * 7, known=40)[1]) and not T(sends([481] * 7, trust=True)[1]), "people it knows, and names you trust, are never held for it")
check(T(sends([481] * 7, chan="#quarrytalk")[1]) and not T(sends([481] * 7, chan="#quarrytalk", botsafe=True)[1]), "on another channel too, but not a Bot-safe one")
m, g = sends([481] * 7, mode="watch"); check(not T(g) and "saw an unknown name that sends automatically (watch)" in did(g, "auto_senders"), "watch only: noted, nothing held")
check(not sends([481] * 7, mode="off")[1].send_times, "off: nothing kept")
m, g = sends([481] * 3); save_now(g); h = sg.SpamGuard(dict(g.file_cfg)); check([len(v) for v in h.send_times.values()] == [4], "a restart keeps the times")
g = setup(auto_senders="on")[1]
for i in range(3200): g._note_send_time(type("E", (), {"sender": f"N{i}", "channel": "Public", "ts": 1.8e9 + i, "sent_ts": None, "exempt": False, "reaction": None})())
check(len(g.send_times) == 3000, "a flood of names can't fill the memory")

# ---- 3. letters in the names of people it knows
ALIKE = sg.LOOKALIKE_CHARS[0]; OTHER = sg.LOOKALIKE_CHARS[1]
def letters(on, count=40):
    m, g = setup(known_letters=on); g.known["Tr" + ALIKE + "il Fox"] = [time.time() - 9 * 86400, time.time() - 3600, count]
    g._known_letters_at = None; m.add("Regular 1", "morning", ["55"]); go(g)
    return [D(m, "Somebody New", ["55"], text) for text in (f"@[Tr{ALIKE}il Fox] see you there", f"s{OTHER}le n{OTHER}w", f"gravel {SOUP}")]
check(letters(False) == ["drop"] * 3, "off: any look-alike letter is junk, as now")
check(letters(True) == ["allow", "drop", "drop"], "on: a reply to someone it knows gets through, other letters and symbols don't")
check(letters(True, count=6) == ["drop"] * 3, "a name it has only just met doesn't open it")

# ---- 4. a hold on new names ends when the made-up names stop
def flood(on, still):
    m, g = setup(newnames_end_sooner=on, newname_flood_action="hold"); now = time.time()
    for i in range(6): m.add(f"Regular {i}", f"chat number {i} about the weather", ["55", "3D"], ago=2900 - i)
    for i in range(9): m.add(rname(), f"this is message{i}", ["C4", "9D"], ago=1500 - i * 60)
    if still: m.add(rname(), "this is another message", ["C4", "9D"], ago=60)
    m.add("Canyon Lee", "just set up here, morning all", ["55", "3D"], ago=30); go(g)
    return g
got = [(on, still, "newnames:Public" in flood(on, still).blocks) for on in (False, True) for still in (False, True)]
check(got == [(False, False, True), (False, True, True), (True, False, False), (True, True, True)], f"an ordinary newcomer no longer keeps it going, a made-up name does ({got})")

# ---- 5. copies of what people said, sent again under their name
SAID = "the ferry leaves at nine tomorrow"
LATER = [0]; real_time = time.time; time.time = lambda: real_time() + LATER[0]
def copied(mode, text=SAID, who="Regular 4", n=6, first=True, **kw):
    """who says something, and someone else sends n copies of it, each a little longer at both ends, by other ways"""
    m, g = setup(copied_lines=mode, spoof_watch=True, **kw); g.homes[who] = {"55": 30}; g.near[g.name_family(who)] = [2] * 10
    if first: m.add(who, text, ["55", "3D"])
    go(g)
    for i in range(n):
        LATER[0] += 450   # the clock moves on between copies
        m.add(who + " " * (i + 1), text + " " * (i + 1), [f"{0xA0 + i:02X}", "77", "78", "79", "7A", "7B", "7C", "7D"]); go(g)
    return m, g
held = lambda g: sum(1 for e in g.events if e.pad and e.matched)
m, g = copied("on"); K = [k for k in g.blocks if k.startswith("copy:")]
check(len(K) == 1 and held(g) == 5 and g.blocks[K[0]]["who"] == "Regular 4", f"the first copy goes out, the rest are held ({held(g)}, {list(g.blocks)})")
check(D(m, "Regular 4   ", ["A9", "78"], SAID + "   ") == "drop" and D(m, "Regular 5", ["A9", "78"], "the ferry leaves at noon") == "allow", "openHop holds the next copy, and nothing from anyone else")
check(D(m, "Regular 4", ["A9", "78"], "morning all, kettle on") == "allow" and D(m, "Regular 4", ["55", "3D"], "morning all, kettle on") == "allow", "anything else that person says gets through, by any way in")
check(not [b for b in g.blocks.values() if b["kind"] in ("imposter", "burst")] and "Regular 4" not in g.on_watch and "Regular 4" not in g.offences and g.homes["Regular 4"].keys() == {"55"}, f"and nothing is held against them ({list(g.blocks)})")
check(g.last_way["Regular 4"][1] == "55>3D", "nor is their usual way in replaced by the copier's")
check(6600 < g.blocks[K[0]]["expires"] - next(e.ts for e in g.events if e.pad) <= 7200, "two hours after the copy that showed it")
off = copied("off")[1]; check(not any(k.startswith("copy:") for k in off.blocks) and not off._said and any(b["kind"] in ("imposter", "repeat") for b in off.blocks.values()), "off: as before, and nothing kept")
w = copied("watch")[1]; check(not any(k.startswith("copy:") for k in w.blocks) and [b["kind"] for b in w.blocks.values()] == [b["kind"] for b in off.blocks.values()] and did(w, "copied_lines") == {"saw a copy of someone's message (watch)"}, "watch only: noted, everything else as before")
g.apply_settings({"copied_lines": "off"}); go(g); check(K[0] not in g.blocks, "switched off, the hold goes at once")
g = copied("on", text="see you soon")[1]; check(any(k.startswith("copy:") for k in g.blocks), "twelve characters are enough")
g = copied("on", text="morning")[1]; check(not any(k.startswith("copy:") for k in g.blocks) and "Regular 4" not in g.on_watch and not [b for b in g.blocks.values() if b.get("who") == "Regular 4"], "a very short one isn't held, as it could be part of anything else they say, but still doesn't count against them")
check(held(copied("on", first=False)[1]) == 4, "when the message itself was never heard, the second copy shows it")
def padded(name, text, before=()):
    m, g = setup(copied_lines="on")
    for t in before: m.add(name, t, ["55"], ago=300)
    go(g); m.add(name, text, ["55"]); go(g); return g.events[-1].resent
check(not padded("Lake Ann ", "on my way ") and not padded("Lake Ann", "on my way ") and not padded("Lake Ann ", "on my way"), "a name or a message that just ends in a space is ordinary")
check(not padded("Lake Ann ", "on my way ", ("off to the lake ", "back at six ")), "also when all of a person's messages do")
check(padded("Lake Ann ", "on my way ", ("on my way",)), "the same message again with both is a copy")
for n in (2, 3, 9): check(not padded("Lake Ann" + " " * n, "on my way" + " " * n), f"{n} spaces after both, never heard before: that alone proves nothing")
def fixed(times, width):   # an app that always fills both out to the same length
    m, g = setup(copied_lines="on")
    for i in range(times): m.add("Lake Ann" + " " * width, "gate is open" + " " * width, ["55"], ago=(times - i) * 1500); go(g)
    return g
for w in (1, 2, 6): g = fixed(4, w); check(not any(e.resent for e in g.events) and not any(k.startswith("copy:") for k in g.blocks), f"an app that always adds {w}: the same again is never a copy")
for first, then in ((0, 2), (2, 3), (3, 1)):
    m, g = setup(copied_lines="on"); m.add("Lake Ann" + " " * first, "gate is open" + " " * first, ["55"], ago=600); go(g); m.add("Lake Ann" + " " * then, "gate is open" + " " * then, ["91"]); go(g)
    check(g.events[-1].resent, f"heard with {first} spaces, then with {then}: a copy")
m, g = setup(copied_lines="on")
own = [" ".join(random.Random(i).sample([a + b for a in ("ba", "ko", "ri", "tu", "me", "lo", "sa", "ni") for b in ("dan", "gel", "mor", "pix", "rut", "ven")], 5)) for i in range(80)]
for i in range(80): m.add(f"Drifter{i}", own[i], [f"{i:02X}", "77"], ago=300)
go(g); check(not any(k.startswith("copy:") for k in g.blocks), "messages heard once are no copies")
for i in range(80): m.add(f"Drifter{i}  ", own[i] + "  ", [f"{i:02X}", "77"])
go(g); check(sum(k.startswith("copy:") for k in g.blocks) == g.COPY_HOLDS_MAX, "at most sixty of these holds at once")
g = copied("on")[1]; g.reset_all(); check(not g._said, "starting again forgets them")
row = next(x for x in copied("on")[1]._seen_ev if x.get("type") == "msg" and x.get("pad")); check(row["pad"] >= 1 and row["sender"] == "Regular 4", "the evidence log says so")
g = setup(copied_lines="on")[1]
for i in range(4100): g._is_copied_line(type("E", (), {"channel": "Public", "sender": f"N{i}", "text": "x", "pad": 0})(), time.time())
check(len(g._said) == 4000, "and a flood can't fill the memory")

# ---- 6. unreadable channel messages: limited only when they are a lot
RADIO = {"spreading_factor": 8, "bandwidth": 62500, "coding_rate": 8, "preamble_length": 16}
def fg(amounts, span=280, **kw):
    m = mock(); g = guard(m, known_min_msgs=3, **LOG, **kw); g.radio = dict(RADIO); g.refresh_openhop_info = lambda *a, **k: None; g.fg_can_act = lambda: True; g.fg["ready"] = True
    g._seen_ev = []; g.ev = g._seen_ev.append
    now = time.time(); one = g.airtime_ms(60); rows = []
    for j, (k, pc) in enumerate(amounts.items()):
        n = round(pc * span * 10 / one)
        rows += [{"id": os.urandom(6).hex(), "timestamp": now - span + span * (i + 0.5) / n + j * 0.013, "type": k, "route": 1, "length": 60, "rssi": -100, "snr": 2.0, "transmitted": False,
                  "is_duplicate": False, "packet_hash": os.urandom(8).hex(), "original_path": json.dumps(["55"] * 20), "payload": "FF" * 30} for i in range(n)]
    for p in sorted(rows, key=lambda p: p["timestamp"]): g.fg_observe(p)
    g.fg.update(limit=18, since=now - 7200, last_step=now); g.fg_decide(now); return g
FEW, MANY, LONG = {5: 12, 0: 8}, {5: 40, 0: 6}, {5: 18, 0: 12}
check([fg(FEW, unread_amount=x).fg["guards"] for x in ("off", "watch", "on")] == [["unread"], ["unread"], []], "a big share of not much: let through only when switched on")
check([fg(MANY, unread_amount=x).fg["guards"] for x in ("off", "on")] == [["unread"]] * 2 and fg(LONG, span=1790, unread_amount="on").fg["guards"] == ["unread"], "a real flood of them, fast or slow, is limited either way")
check(len(did(fg(FEW, unread_amount="watch"), "unread_amount")) == 1 and len(did(fg(FEW, unread_amount="on"), "unread_amount")) == 1 and not did(fg(MANY, unread_amount="on"), "unread_amount"), "both are counted, and only when it makes a difference")
g = fg({5: 12, 2: 14, 0: 4}, unread_amount="on"); check(g.fg["guards"] == [] and g.unread_air and g.direct_air and not {id(x) for x in g.unread_air} & {id(x) for x in g.direct_air}, "the two kinds are counted apart")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
