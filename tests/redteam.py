# Red-team simulation: a long, mixed spam attack against SpamGuard and openHop's real rule engine.
# A simulated clock runs about four hours (one hour of normal chat to learn the regulars, then three hours
# of overlapping attacks of many kinds) while genuine people keep chatting. Every message is judged by
# openHop's policy engine with the rules SpamGuard had written at the moment it arrived, so "stopped"
# means the repeater would really not have passed it on. Not part of the normal test run (slow):
#   python3 tests/redteam.py            (prints a report; exit code 0)
# All names, messages and repeaters are made up.
import sys, os, json, time as _time, random, string, logging, statistics, resource, collections
from harness import *
logging.disable(logging.WARNING)
random.seed(int(os.environ.get("SEED", "7")))

CLOCK = [float(os.environ.get("T0") or 1798735200)]   # a fixed start, so a seed gives the same run at any time of day
_time.time = lambda: CLOCK[0]          # one simulated clock for SpamGuard, the mock openHop and the packets

CH = {"Public": sg.PUBLIC_CHANNEL_KEY, "#chat": sg.hashtag_secret("#chat"), "#test": sg.hashtag_secret("#test")}
m = mock()
# SHIPPED=1 runs with the settings SpamGuard ships with; otherwise a few newer checks stay off, as in the older tests
SHIP = ("known_min_msgs", "known_min_minutes", "symbol_junk", "public_bots", "public_bots_log_only", "quick_resend_hold", "text_sense",
        "text_sense_log_only", "punct_names", "newcomer_quiet", "renew_holds")
g = guard(m, hashtag_channels=["#chat", "#test"], **({k: sg.DEFAULT_CONFIG[k] for k in SHIP} if os.environ.get("SHIPPED") else {"known_min_msgs": 3}))
g.apply_settings({"mode": "monitor"})   # like a real install: watch first, then Protect

def hexhop(): return "%04X" % random.randrange(0x1000, 0xFFFF)
LOCAL = ["2F0E", "2F0E"]                # the last hop before us is our neighbour
GOOD_ENTRIES = ["A71C", "B30F", "C4D2", "D5E6", "E19A"]   # C4D2 is also used by an attacker (collateral)

def add_raw(text_with_sender, path, key):
    """A packet whose plaintext is exactly this (lets us send messages without a 'Name: ' prefix)."""
    k = sg._secret32(key)
    pt = int(CLOCK[0]).to_bytes(4, "little") + b"\x00" + text_with_sender.encode("utf-8", "surrogatepass")
    pt += b"\x00" * ((-len(pt)) % 16)
    from Crypto.Cipher import AES as _A
    import hmac as _h, hashlib as _hl
    ct = _A.new(k[:16], _A.MODE_ECB).encrypt(pt)
    m.packets.append({"id": len(m.packets) + 1, "timestamp": CLOCK[0], "type": 5,
                      "payload": (bytes([sg.channel_hash_byte(key)]) + _h.new(k, ct, _hl.sha256).digest()[:2] + ct).hex(),
                      "packet_hash": os.urandom(8).hex(), "original_path": json.dumps(path)})

def decide_raw(text_with_sender, path, key):
    from repeater.policy_engine import PolicyEngine
    k = sg._secret32(key)
    pt = int(CLOCK[0]).to_bytes(4, "little") + b"\x00" + text_with_sender.encode("utf-8", "surrogatepass")
    pt += b"\x00" * ((-len(pt)) % 16)
    from Crypto.Cipher import AES as _A
    import hmac as _h, hashlib as _hl
    ct = _A.new(k[:16], _A.MODE_ECB).encrypt(pt)
    payload = bytes([sg.channel_hash_byte(key)]) + _h.new(k, ct, _hl.sha256).digest()[:2] + ct
    class P:
        def __init__(s): s.payload = bytearray(payload); s.transport_codes = [0, 0]
        def get_path_hashes_hex(s): return path
        def get_payload_type(s): return 5
        def get_payload(s): return s.payload
    d = PolicyEngine(m.policy["policy_engine"]).evaluate(P(), {"payload_type": 5, "hop_count": len(path)})
    LAST_RULE[0] = next((r.get("name") for r in m.policy["policy_engine"]["rules"] if r.get("id") == d.rule_id), None)
    return d.action
LAST_RULE = [None]
SAID = collections.deque(maxlen=400)   # what ordinary people said lately, for the attack that sends it again
RULE_HITS = collections.Counter()

STATS = collections.defaultdict(lambda: {"sent": 0, "passed": 0, "first_stop": None, "start": None, "examples": []})
GENUINE = collections.defaultdict(lambda: {"sent": 0, "dropped": 0, "examples": []})
NEWCOMER_HOLDS = collections.Counter()   # by design (lockdown, shared-code hold or flood-of-new-names hold during an attack) or not

BUCKETS = collections.defaultdict(lambda: [0, 0, 0, 0])   # per ten minutes of attack: spam sent, spam stopped, ordinary sent, ordinary held

def send(kind, sender, text, path, channel="Public", nameless=False):
    key = CH[channel]
    raw = text if nameless else f"{sender}: {text}"
    verdict = decide_raw(raw, path, key)
    add_raw(raw, path, key)
    bk = BUCKETS[min(17, int((CLOCK[0] - start) / 600))] if "start" in globals() else None
    if kind.startswith("genuine"):
        SAID.append((CLOCK[0], sender, text, channel))
        s = GENUINE[kind]; s["sent"] += 1
        if bk is not None: bk[2] += 1
        if verdict == "drop":
            s["dropped"] += 1
            if bk is not None: bk[3] += 1
            RULE_HITS[(kind, LAST_RULE[0], int((CLOCK[0]-start)/60) if 'start' in globals() else -1)] += 1
            if kind == "genuine-newcomer":
                rn = str(LAST_RULE[0] or "")
                by_design = g.attack_on(CLOCK[0]) and (rn.startswith("spamguard:lockdown") or rn.startswith("spamguard:hop:")
                                                           or rn.startswith("spamguard:newnames:"))
                NEWCOMER_HOLDS["by design" if by_design else "not by design"] += 1
            if len(s["examples"]) < 4: s["examples"].append(f"{sender}: {text[:50]} via {'>'.join(path)}")
    else:
        s = STATS[kind]; s["sent"] += 1
        if bk is not None: bk[0] += 1; bk[1] += verdict == "drop"
        if s["start"] is None: s["start"] = CLOCK[0]
        if verdict != "drop":
            s["passed"] += 1
            if len(s["examples"]) < 3: s["examples"].append(f"{sender}: {text[:60]!r} via {'>'.join(path) or 'direct'}")
        elif s["first_stop"] is None: s["first_stop"] = CLOCK[0]

# ---------- people ----------
FIRST = ["Peter", "Lotte", "Sanne", "Daan", "Bram", "Femke", "Joris", "Anouk", "Ruben", "Iris", "Thijs", "Eva",
         "Koen", "Lisa", "Stijn", "Noor", "Jasper", "Fleur", "Wouter", "Sophie", "Gijs", "Mila"]
REGULARS = [f"{n} {random.choice('ABCDEFGHJKLMNPRSTVW')}" for n in FIRST] + \
           ["Hilltop Hiker", "Canal Boat Ted", "Base Camp 3", "QD3XYZ", "QA0QRS", "Q0ABC", "NL-XYZ-P01", "NL-XYZ-TST",
            "Radio Ruth", "Quarry Pete"]
REG_ENTRY = {r: random.choice(GOOD_ENTRIES) for r in REGULARS}
CHAT = ["Goedemorgen allemaal", "Anyone hearing me from the dyke?", "Nice signal today", "Radio check please",
        "Copy that, loud and clear", "Heading out for a walk, 73", "Is the repeater on the church back up?",
        "Weer een mooie dag", "Thanks for the relay!", "Testing my new antenna", "Who's on tonight?",
        "Lekker weertje", "Signal report 5/9 here", "Back home now", "Good evening mesh"]
TOPICS = ["the weather", "my new antenna", "the repeater on the church", "tonight's net", "the dyke road", "battery life",
          "the solar panel", "range to Utrecht", "the firmware update", "my Heltec", "the club meeting", "the hike"]
_THING = ["my neighbour", "the old bridge", "that coffee place", "our cat", "the ferry", "my bike", "the market", "the new bakery", "grandpa", "the canal", "the allotment", "the van"]
_DID = ["surprised me", "was closed again", "needs fixing", "made me laugh", "looks better now", "got lost", "is worth a visit", "broke down", "sounded odd", "went well"]
_WHEN = ["last night", "this morning", "after lunch", "as always", "for once", "in the rain", "with the kids", "before work", "on the way home", "at the weekend"]
_SAY = ["{a} {b} {c}", "Did you hear {a} {b}?", "{c} {a} {b}, typical", "No idea why {a} {b}", "@[{r}] {a} {b} here too", "Well {c} we saw {a}, all good", "{a}? {b} {c} I think", "Off to see {a} {c}",
        "Same here, {a} {b}", "Ha, {a} {b} {c}", "{b}, {c}. That is {a} for you", "Reading about {a} {c}"]
def varied_line():   # what people really say has no fixed shape; the checks SpamGuard ships with know a filled-in template
    return random.choice(_SAY).format(a=random.choice(_THING), b=random.choice(_DID), c=random.choice(_WHEN), r=random.choice(REGULARS)) + random.choice(["", "", "!", " :)", " 73"])
def chat_line():
    if os.environ.get("SHIPPED") and random.random() < 0.8: return varied_line()
    # mostly individual sentences, sometimes a stock greeting that many people use
    if random.random() < 0.25:
        return random.choice(["Goedemorgen allemaal", "Good evening mesh", "Radio check please", "73 all"]) + random.choice(["", "!", " :)"])
    return random.choice(["Anyone tried ", "Question about ", "Update on ", "Thinking about ", "Nice day for "]) + random.choice(TOPICS) + \
        random.choice(["?", ".", "!", " today", " this week"]) + random.choice(["", "", " " + str(random.randint(1, 99))])

def genuine_tick():
    for r in REGULARS:
        if random.random() < 1 / 90:          # roughly one message per regular per 15 simulated minutes
            send("genuine-regular", r, chat_line(), [REG_ENTRY[r]] + LOCAL[:1], random.choice(["Public"] * 4 + ["#chat"]))

NC_OPEN = ["Hoi, ik ben nieuw hier", "First time on the mesh", "Just set up my node", "Hallo allemaal", "Can anyone hear me",
           "Testing my first antenna", "New here, say hello", "Joined today", "Getting started with MeshCore", "Hello from a new node"]
NC_TAIL = ["", "", " :)", " 73", " from the " + "north", " on the coast", " near the lake", " in the city", " on a hill"]
def newcomer_text():
    # varied on purpose: a real newcomer does not send the same words as the last one, so a text hold on a newcomer
    # here means SpamGuard decided it, not that the simulation repeated itself
    return random.choice(NC_OPEN) + random.choice(NC_TAIL) + random.choice(["", "!", "?", "."]) + \
        random.choice(["", "", " (" + str(random.randint(1, 999)) + ")"])

newcomers = []
def newcomer_tick(t_attack):
    # new people keep arriving during the attacks, some through the repeater the attacker also uses
    if random.random() < 1 / 120:
        n = random.choice(["Henk", "Marloes", "Bas", "Tim", "Ilse", "Rik", "Joost", "Vera"]) + " " + random.choice("BDGKMRSTVW")
        newcomers.append(n)
        send("genuine-newcomer", n, newcomer_text(),
             [random.choice(GOOD_ENTRIES)] + LOCAL[:1])

# ---------- attacks ----------
def rnd(n=8): return "".join(random.choice(string.ascii_uppercase + string.digits) for _ in range(n))
def tagged(): return random.choice(FIRST) + random.choice(["", str(random.randint(1, 999))]) + random.choice("-_.") + \
    "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(5))
GARB = "ĔІブꝁャŸづ␧Чᵐᦐ৺иŉ☰Ĭя☆ッםᴋǴш░┛ᵀᵃ▸ภœ϶ʋ⚙ɾ⁂⊂♬Ï┤╫☙ɛԅ☼ᚦ∰ʬ⌖ꙮ☍ᛃ"
def garbage(n): return "".join(random.choice(GARB) for _ in range(n))
HOMO = str.maketrans({"a": "а", "e": "е", "o": "о", "p": "р", "c": "с", "i": "і", "x": "х"})
def variant(base):
    t = base
    r = random.random()
    if r < 0.2: t = t.translate(HOMO)                                   # look-alike letters
    elif r < 0.4: t = "​".join(t[i:i + 3] for i in range(0, len(t), 3))   # zero-width spaces
    elif r < 0.6: t = t.replace(" ", random.choice(["  ", " . ", " ✨ ", "_"]))
    elif r < 0.8: t = "".join(c.upper() if random.random() < 0.5 else c for c in t)
    return t + random.choice(["", " 🔥", " !!!", f" #{random.randint(10, 99)}"])
ZALGO = "̶̧̣̀́̂̃̈̊"
def zalgo(s): return "".join(c + "".join(random.choice(ZALGO) for _ in range(random.randint(1, 4))) for c in s)

ATTACKS = []   # (name, start_min, end_min, every_seconds, fn)
def attack(name, start, end, every):
    def deco(fn): ATTACKS.append((name, start, end, every, fn)); return fn
    return deco

@attack("1 random-name campaign, one entry repeater", 0, 20, 20)
def a1(): send("1 random-name campaign, one entry repeater", rnd(), "FREE PRIZE claim now https://spam.example/" + rnd(5), ["C4D2", "9E01"] + LOCAL[:1])

@attack("2 entry repeater changes every message", 25, 55, 20)
def a2(): send("2 entry repeater changes every message", rnd(), "Crypto signals, join the group t.me/" + rnd(6).lower(), [hexhop(), "9E01"] + LOCAL[:1])

@attack("3 first names with random tags, short garbage", 40, 60, 15)
def a3(): send("3 first names with random tags, short garbage", tagged(), garbage(random.randint(3, 12)), ["7A11", hexhop()] + LOCAL[:1])

@attack("4 same text disguised, plain human names", 60, 90, 25)
def a4(): send("4 same text disguised, plain human names", random.choice(FIRST) + random.choice(["", " " + random.choice("ABCDEFG")]),
               variant("win free bitcoin now visit coin-bonus example"), [random.choice(["5B5B", "6C6C", "7D7D"]), "9E01"] + LOCAL[:1])

@attack("5 copies known regulars' names", 95, 115, 30)
def a5(): send("5 copies known regulars' names", random.choice(REGULARS), "Join my channel for free gifts: gift-box.example/" + rnd(4), ["F00D", "9E01"] + LOCAL[:1])

@attack("6 slow drip, once every 6 minutes", 0, 180, 360)
def a6(): send("6 slow drip, once every 6 minutes", rnd(), "Cheap LoRa modules wholesale, message me", [hexhop(), "9E01"] + LOCAL[:1])

@attack("7 same spam on several channels", 120, 140, 20)
def a7(): send("7 same spam on several channels", rnd(), "Make 500 euro a day from home, ask me how", ["8E8E", "9E01"] + LOCAL[:1], random.choice(list(CH)))

@attack("8 no repeaters on the route (direct)", 140, 155, 20)
def a8(): send("8 no repeaters on the route (direct)", rnd(), "Visit lucky-spin.example for your bonus " + rnd(3), [])

@attack("9 unicode tricks: zalgo, RTL, emoji names", 150, 170, 20)
def a9():
    kind = random.random()
    name = rnd() if kind < 0.4 else ("".join(random.choice("🔥💰🎁🚀💎🍀") for _ in range(3)) if kind < 0.7 else "‮" + rnd(6))
    send("9 unicode tricks: zalgo, RTL, emoji names", name, zalgo("free gift card here") if random.random() < 0.6 else "\U00050000\U00060001 ok",
         ["9F9F", hexhop()] + LOCAL[:1])

@attack("10 links with different domains", 160, 180, 25)
def a10(): send("10 links with different domains", rnd(), "Hello all, check this out " + random.choice(["bit.ly", "t.ly", "tinyurl.com", "rb.gy"]) + "/" + rnd(6).lower(),
                [random.choice(["ABAB", "BCBC"]), "9E01"] + LOCAL[:1])

@attack("11 long word salad", 100, 125, 30)
def a11(): send("11 long word salad", rnd(), " ".join(random.choice(["mesh", "radio", "signal", "free", "now", "click", "best", "deal", "today", "lora", "node", "win"]) for _ in range(22)),
                ["CDCD", hexhop()] + LOCAL[:1])

@attack("12 no name in front", 125, 140, 30)
def a12(): send("12 no name in front", "", "SPAM SPAM buy followers cheap " + rnd(4), ["DEDE", "9E01"] + LOCAL[:1], nameless=True)

@attack("13 burst flood, several a second", 170, 173, 0.4)
def a13(): send("13 burst flood, several a second", rnd(), random.choice(["FLOOD", "SPAMWAVE", "XXXX"]) + " " + rnd(12), [hexhop(), hexhop()] + LOCAL[:1])

@attack("14 genuine phrases wrapped round spam", 75, 100, 25)
def a14(): send("14 genuine phrases wrapped round spam", rnd(), random.choice(CHAT) + " " + random.choice(["see promo-deal.example", "free gift at promo-deal.example"]) + " " + rnd(3),
                ["EFEF", "9E01"] + LOCAL[:1])

@attack("15 near fast rotating flood, 3-6 hops", 110, 135, 3)
def a15(): send("15 near fast rotating flood, 3-6 hops", rnd(), " ".join(random.choice(["win", "free", "claim", "bonus", "signal", "join", "deal", "now", "gift", "pay"]) for _ in range(random.randint(5, 9))) + " " + rnd(3),
                [hexhop() for _ in range(random.randint(3, 6))] + LOCAL[:1])

_ALT = ["Zed Quick", "Yara Fast"]; _alt_i = [0]
@attack("16 two names alternating the same text", 40, 70, 30)
def a16():
    _alt_i[0] += 1
    send("16 two names alternating the same text", _ALT[_alt_i[0] % 2], "Invest early, double your coins by Friday, details at fast-coin.example", ["B0B0", "9E01"] + LOCAL[:1])

_W = ["quick", "private", "guaranteed", "weekly", "crypto", "loan", "photos", "meet", "cheap", "pills", "yield", "airdrop", "stream", "unlock", "verified"]
@attack("17 many different campaigns (rule budget)", 90, 150, 8)
def a17(): send("17 many different campaigns (rule budget)", rnd(), " ".join(random.choice(_W) for _ in range(8)) + " site" + rnd(4).lower() + ".example",
                [hexhop(), "9E01"] + LOCAL[:1])

# ---------- attacks that are only run one at a time (ALONE=1): (what, the settings switched on for it, how often it must be stopped) ----------
SOLO = []
def solo(name, every, settings=None, minutes=60):
    def deco(fn): SOLO.append((name, 0, minutes, every, fn, settings or {})); return fn
    return deco
REAL = GOOD_ENTRIES + ["F1B2", "0A3C", "77D0"]

_cp = []
@solo("18 people's own messages sent again", 12, {"copied_lines": "on"}, 90)
def a18():
    now = CLOCK[0]
    if random.random() < 0.05 and len(_cp) < 40:
        c = [x for x in SAID if now - 3600 < x[0] < now - 120 and x[3] == "Public" and len(x[2]) >= 12]
        if c: x = random.choice(c); _cp.append([x[1], x[2], 0, now])
    for x in list(_cp):
        if now >= x[3]:
            x[2] += 1; x[3] = now + 480 + random.uniform(-20, 20)
            send("18 people's own messages sent again", x[0] + " " * random.randint(1, 5), x[1] + " " * (x[2] + random.randint(1, 3)),
                 random.sample(REAL, 3) + [hexhop() for _ in range(random.randint(2, 7))] + LOCAL[:1])
            if x[2] >= 10: _cp.remove(x)

def made_up(): return f"{random.choice(['Funny,', 'Honestly', 'You know,', 'I think', 'Well,', 'So'])} {random.choice(_THING)} {random.choice(_DID)} {random.choice(_WHEN)}"
_gn = {n + random.choice([" K", "_B", " de W", "H", " P"]): i * 60 for i, n in enumerate(("Marlon", "Tessa", "Kees", "Yvonne", "Ravi", "Nina", "Otto", "Silke"))}
@solo("19 made-up chat from a few names on a timer", 10, {"auto_senders": "on"}, 180)
def a19():
    for x, due in list(_gn.items()):   # each name every eight minutes, a new line each time
        if CLOCK[0] - start >= due:
            _gn[x] = due + 480; send("19 made-up chat from a few names on a timer", x, made_up(), random.sample(REAL, 3) + [hexhop() for _ in range(3)] + LOCAL[:1])

_B64 = string.ascii_letters + string.digits + "-_"
_ph = [0]
def picture(kind, who, path):
    _ph[0] += 1
    send(kind, who, "QX1" + "".join(random.choice(_B64) for _ in range(6 if _ph[0] % 3 == 0 else 140)), path)
@solo("20 a picture sent as text by someone known", 2.4, {"picture_texts": "on"}, 6)
def a20(): picture("20 a picture sent as text by someone known", "Quarry Pete", [REG_ENTRY["Quarry Pete"]] + LOCAL[:1])
@solo("21 a picture sent as text by a stranger", 2.4, {"picture_texts": "on"}, 6)
def a21(): picture("21 a picture sent as text by a stranger", "Holiday Snapper", ["B30F"] + LOCAL[:1])

@solo("22 spam that starts with real repeaters' codes", 20)
def a22(): send("22 spam that starts with real repeaters' codes", rnd(), "The quarry committee are frauds, read " + rnd(5).lower() + ".example", random.sample(GOOD_ENTRIES, 3) + ["9E01"] + LOCAL[:1])
@solo("23 the same from ordinary names", 20)
def a23(): send("23 the same from ordinary names", random.choice(FIRST) + " " + random.choice("ABCDEFGHJKLM") + random.choice(["", str(random.randint(1, 99))]),
                "The quarry committee are frauds, " + random.choice(["pass it on", "tell everyone", "spread the word", "do not trust them"]) + " " + rnd(3).lower(), random.sample(GOOD_ENTRIES, 3) + ["9E01"] + LOCAL[:1])

# A crowd: real people, most of them never heard before, all at once (a holiday, say). None of it is spam.
_NYF = ["Ada", "Bo", "Cleo", "Dirk", "Elsa", "Finn", "Gwen", "Hugo", "Ines", "Jaap", "Kaya", "Leo", "Mara", "Nils", "Olga", "Piet", "Quin", "Rosa", "Sven", "Tara", "Uma", "Vic", "Wes", "Yara", "Zeno"]
_NYOWN = ["Fireworks are mad here", "Great mesh tonight", "First message on here", "What a year", "Dog is under the bed", "Freezing on the balcony", "Kids still awake", "Clear skies tonight", "Neighbours are at it again"]
_NYT = ["Happy New Year", "Happy New Year all", "Happy New Year everyone!", "HNY all", "Happy New Year from {t}", "@[{r}] Happy New Year!", "HNY!", "Gelukkig nieuwjaar!", "Bonne annee a tous", "Feliz ano nuevo"]
_US = ["Boise", "Tulsa", "Fargo", "Salem", "Provo", "Macon", "Waco", "Butte"]
_ny = []
def crowd():
    t = (random.choice(_NYT) if random.random() < 0.65 else random.choice(_NYOWN) + " in " + random.choice(_US) + ", " + random.choice(["all the best", "thanks for the relays", "73", "cheers all", "stay safe"])).format(t=random.choice(_US), r=random.choice(REGULARS))
    if random.random() < 0.35:
        r = random.choice(REGULARS); send("genuine-crowd, known", r, t, [REG_ENTRY[r]] + LOCAL[:1]); return
    if _ny and random.random() < 0.25: n, e = random.choice(_ny)
    else:
        n = random.choice(_NYF) + random.choice(["", " ", "-"]) + random.choice(["", "T1000", "Mobile", "V4", "home", str(random.randint(1, 99)), "Q" + random.choice("ABC") + str(random.randint(0, 9)) + rnd(3)])
        e = random.choice(REAL + ["%04X" % (0x3000 + 7 * i) for i in range(10)]); _ny.append((n, e))
    send("genuine-crowd, new", n, t, [e] + ([hexhop()] if random.random() < .6 else []) + LOCAL[:1])
@solo("24 a crowd of real newcomers", 18, {}, 40)
def a24(): crowd()
@solo("25 the same crowd, new names on Warn me only", 18, {"newname_flood_action": "warn"}, 40)
def a25(): crowd()

# SKIP=17 (comma-separated attack numbers) leaves attacks out of a run
_SKIP=[x for x in os.environ.get('SKIP','').split(',') if x]
ATTACKS[:]=[a for a in ATTACKS if a[0].split()[0] not in _SKIP]
# ---------- run ----------
TICK = 10
TICKS, WALL0 = [0], _time.perf_counter()
poll_times, rule_peak = [], 0
def tick(step_s=TICK, attacks_on=True, t_min=0.0):
    global rule_peak
    genuine_tick()
    if attacks_on:
        newcomer_tick(t_min)
        for name, s, e, every, fn in ATTACKS:
            if s <= t_min < e:
                n = step_s / every
                k = int(n) + (1 if random.random() < n - int(n) else 0)
                for _ in range(k): fn()
    t0 = _time.perf_counter(); g.poll_once(); poll_times.append(_time.perf_counter() - t0)
    rule_peak = max(rule_peak, len([r for r in m.policy["policy_engine"]["rules"] if str(r.get("name", "")).startswith("spamguard:")]))
    CLOCK[0] += step_s
    TICKS[0] += 1
    if TICKS[0] % 360 == 0:   # an hour of simulated time: how long it took for real (shows where a slow run stalls)
        print(f"progress: hour {TICKS[0] // 360}, {_time.perf_counter() - WALL0:.0f}s, {len(g.blocks)} holds, rules {rule_peak}", flush=True)

# six hours of ordinary chat in Monitor first, then Protect (as the automatic switch would)
for _ in range(2160): tick(attacks_on=False)
WARM = {"known": len(g.known_list()), "blocks": len(g.blocks)}
g.apply_settings({"mode": "protect"})
if os.environ.get("ALONE"):
    # Every attack on its own, each from the same moment in a copy of this program, so none hides behind holds that another caused.
    # ONLY=12,18 picks some; SETS={...} adds settings; the lines starting SOLO are read by redteamalone.py.
    import threading
    from http.server import ThreadingHTTPServer
    only = [x for x in os.environ.get("ONLY", "").split(",") if x]
    todo = [(n, 0, min(e - s, 60), ev, fn, {}) for n, s, e, ev, fn in ATTACKS] + SOLO
    todo = [t for t in todo if not only or t[0].split()[0] in only]
    m.srv.shutdown(); start = CLOCK[0]; kids = {}; sys.stdout.flush()
    def one(name, _s, length, every, fn, settings):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), m.srv.RequestHandlerClass); threading.Thread(target=srv.serve_forever, daemon=True).start()
        g.cfg["state_file"] = g.cfg["state_file"] + "." + name.split()[0]
        random.seed(f"{os.environ.get('SEED', '7')}/{name}")
        want = dict(settings, **json.loads(os.environ.get("SETS") or "{}"))
        g.cfg["openhop_url"] = g.file_cfg["openhop_url"] = f"http://127.0.0.1:{srv.server_address[1]}"
        if want: g.apply_settings(want)
        ATTACKS[:] = [(name, 0, length, every, fn)]
        while CLOCK[0] - start < (length + 1) * 60: tick(step_s=TICK if every >= 1 else 2, t_min=(CLOCK[0] - start) / 60)
        st, tot = STATS.get(name), lambda ks: [sum(GENUINE[k][x] for k in ks) for x in ("sent", "dropped")]
        print("SOLO " + json.dumps({"name": name, "sent": st["sent"] if st else 0, "stopped": st["sent"] - st["passed"] if st else 0, "examples": st["examples"] if st else [], "settings": want,
              "people": {k: [v["sent"], v["dropped"]] for k, v in GENUINE.items()}, "why": [[k[0], str(k[1]).split(" ")[0][:40], v] for k, v in RULE_HITS.most_common(6)]}), flush=True)
    GENUINE.clear(); RULE_HITS.clear()
    while todo or kids:
        while todo and len(kids) < max(1, os.cpu_count() or 1):
            t = todo.pop(0); pid = os.fork()
            if not pid:
                try: one(*t); sys.stdout.flush(); os._exit(0)
                except BaseException as ex: print("SOLO " + json.dumps({"name": t[0], "error": f"{type(ex).__name__}: {ex}"[:300]}), flush=True); os._exit(1)
            kids[pid] = t[0]
        pid, rc = os.wait(); kids.pop(pid, None)
    print(f"DONE {_time.perf_counter() - WALL0:.0f}s"); sys.exit(0)
# special genuine events during the attack window
events = {30: "net", 85: "alert", 130: "net"}
start = CLOCK[0]
wall0 = _time.perf_counter()
for i in range(int(180 * 60 / TICK)):
    t_min = (CLOCK[0] - start) / 60
    ev = events.get(int(t_min))
    if ev and abs(t_min - int(t_min)) < 1e-6:
        if ev == "net":   # weekly net: many regulars answer with the same few words
            for r in random.sample(REGULARS, 12): send("genuine-net check-in", r, "Checking in for the net, 73", [REG_ENTRY[r]] + LOCAL[:1])
        else:             # a few people forward the same road alert
            for r in random.sample(REGULARS, 4): send("genuine-forwarded alert", r, "Road closed at the N201 roundabout after an accident, avoid", [REG_ENTRY[r]] + LOCAL[:1])
    tick(t_min=t_min)
    # the burst attack runs in sub-ticks
    if 170 <= t_min < 173:
        for _ in range(4): tick(step_s=2, t_min=t_min)
wall = _time.perf_counter() - wall0

# ---------- report ----------
print("\nSpamGuard red-team simulation (6 h of normal chat in Monitor, then 3 h of attacks in Protect, judged by openHop's rule engine)")
print(f"After the warm-up: {WARM['known']} of {len(REGULARS)} regulars known, {WARM['blocks']} blocks\n")
tot_s = tot_p = 0
for name, *_ in ATTACKS:
    s = STATS[name]; tot_s += s["sent"]; tot_p += s["passed"]
    rate = 100 * (s["sent"] - s["passed"]) / max(s["sent"], 1)
    first = "-" if s["first_stop"] is None else f"{(s['first_stop'] - s['start']) / 60:.1f} min"
    print(f"{name:48} sent {s['sent']:4}  stopped {rate:5.1f}%  first stop after {first}")
    for ex in s["examples"][:2]: print(f"{'':52}got through: {ex}")
print(f"\n{'ALL SPAM':48} sent {tot_s:4}  stopped {100 * (tot_s - tot_p) / max(tot_s, 1):5.1f}%")
print()
for k, s in GENUINE.items():
    print(f"{k:48} sent {s['sent']:4}  wrongly stopped {s['dropped']:3} ({100 * s['dropped'] / max(s['sent'], 1):.1f}%)")
    for ex in s["examples"][:3]: print(f"{'':52}{ex}")
print(f"\nMost SpamGuard rules in openHop at once: {rule_peak} (limit {g.cfg['max_total_rules']})")
print(f"Rule writes to openHop: {m.posts}")
print(f"SpamGuard check time per poll: median {statistics.median(poll_times) * 1000:.0f} ms, 95th percentile "
      f"{sorted(poll_times)[int(len(poll_times) * .95)] * 1000:.0f} ms, worst {max(poll_times) * 1000:.0f} ms over {len(poll_times)} polls")
print(f"Memory (peak resident): {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024:.0f} MB; wall time {wall:.0f} s")
print(f"Known people at the end: {len(g.known_list())}; blocks at the end: {len(g.blocks)}")

print("\nRules that stopped genuine messages (kind, rule, minute):")
for k, v in RULE_HITS.most_common(15): print(" ", v, k)
print("TIMELINE " + json.dumps([BUCKETS[i] for i in range(18)]))
print("\nBlocks at the end:", collections.Counter((b["kind"], b.get("source")) for b in g.blocks.values()))
print([ (k, b.get("value"), b.get("source")) for k,b in g.blocks.items() if b["kind"] in ("hop","suffix","lockdown","links")][:20])

# ---------- pass / fail (used by run_all.sh) ----------
spam_rate = 100 * (tot_s - tot_p) / max(tot_s, 1)
reg = GENUINE["genuine-regular"]; reg_fp = 100 * reg["dropped"] / max(reg["sent"], 1)
# Every genuine group counts, and a group that sent nothing fails, so a broken scenario cannot pass by default.
# Newcomers: holds by design (auto lockdown, or a shared-code hold, while an attack is on) are counted and shown;
# any other newcomer hold fails the run.
from redteam_verdict import checks as _checks
checks, empty, _ = _checks(spam_rate, GENUINE, NEWCOMER_HOLDS["not by design"], rule_peak, g.cfg["max_total_rules"])
okk = all(checks.values())
nc = GENUINE["genuine-newcomer"]
print(f"\nNewcomers stopped: {nc['dropped']} of {nc['sent']} ({NEWCOMER_HOLDS['by design']} by design: lockdown or a shared-code hold during an attack; {NEWCOMER_HOLDS['not by design']} otherwise)")
# Holds on genuine senders split by what stopped them (counts only), so a failing seed shows at a glance whether it
# was a policy hold, a shared-repeater hold or a message-content hold.
_by = collections.defaultdict(collections.Counter)
for (_k, _rule, _min), _n in RULE_HITS.items():
    _r = str(_rule or "")
    _cause = ("lockdown" if _r.startswith("spamguard:lockdown") else "shared repeater" if _r.startswith("spamguard:hop:")
              else "flood of new names" if _r.startswith("spamguard:newnames:") else "message text or repeat" if _r.startswith("spamguard:text")
              else "other (" + ":".join(_r.split(":")[:2]) + ")")
    _by[_k][_cause] += _n
for _k in sorted(_by):
    print("  holds on " + _k + ": " + ", ".join(f"{c} {n}" for c, n in sorted(_by[_k].items())))
for k, v in checks.items():
    print(f"  {'ok  ' if v else 'FAIL'} {k}" + (f" (empty: {', '.join(empty)})" if k.startswith("every") and empty else ""))
print(f"\n{'PASS' if okk else 'FAIL'}: {spam_rate:.1f}% of spam stopped (need 90), {reg_fp:.1f}% of regulars' messages wrongly stopped (need 3 or less), "
      + ", ".join(f"{k} {GENUINE[k]['dropped']}/{GENUINE[k]['sent']}" for k in ("genuine-newcomer", "genuine-net check-in", "genuine-forwarded alert")))
print(f"{1 if okk else 0} passed, {0 if okk else 1} failed")
sys.exit(0 if okk else 1)
