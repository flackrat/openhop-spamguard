# A small made-up evidence set in the shape replay.py reads: ordinary chat in several languages, regulars,
# newcomers and a scheduled status line, mixed with four kinds of spam. Fixed seed, so each release is measured on
# the same scenarios. Every name, text and route here is invented. Nothing in it comes from a real log.
import random

T0 = 1790000000.0
HOUR = 3600
DAY = 86400

REGULARS = ["Quarry Pete", "Harbour Dan", "Lena Moor", "Ola Fjell", "Sophie Rive", "Marta Weg"]
PARTS = {
    "en": (["morning all", "evening all", "hello again", "afternoon everyone", "hi folks"],
           ["anyone about on the north side", "signal report please from the valley", "heard you fine on the ridge",
            "the slate yard repeater looks up", "cable run is {n} m and the mast is {m} m", "thanks for the relay earlier",
            "battery is at {n}% after the cold night", "the net is on at {n} tonight", "just back from the hill, {n} dB over noise",
            "road past the farm is closed until {m}", "antenna swap done, much better now", "weather is turning, wind up to {n} mph"]),
    "de": (["Guten Morgen zusammen", "Hallo zusammen", "Guten Abend"],
           ["jemand auf dem Kamm unterwegs", "Empfang ist heute gut, {n} MHz sauber", "Danke fürs Weiterleiten aus Köln",
            "der Mast steht jetzt, Kabel {n} m²", "Wetter wird schlechter, Wind bis {n} km/h"]),
    "fr": (["Bonjour à tous", "Salut tout le monde", "Bonsoir"],
           ["il fait très beau aujourd'hui", "je vous reçois bien depuis la colline", "rendez-vous ce soir à {n} h sur le canal habituel",
            "merci pour le relais, câble de {n} m"]),
    "no": (["God morgen alle sammen", "Hei på dere", "God kveld"],
           ["noen på åsen i dag", "pris for kabelen var {n}€ i måneden", "takk for hjelpen fra Ålesund", "vind opp til {n} m/s i kveld"]),
}
SHORT = ["ok thanks", "73 all", "good copy here"]


def _chat(r, lang):
    greet, body = PARTS[lang]
    return f"{r.choice(greet)}, {r.choice(body).format(n=r.randint(2, 98), m=r.randint(3, 19))}"


NEWCOMER_LINES = ["Hi all, just set up my first node in {place}, can anyone hear me?", "Hello from {place}, new here, how does the mesh work with a {radio}",
                  "Anyone near {place}? testing my new antenna on the {radio}"]
PLACES = ["the old mill", "Hartley Green", "the station road", "Westfield", "the allotments", "Cobb Lane"]
RADIOS = ["small handheld", "roof dipole", "loft yagi", "garden vertical", "van mounted whip"]
SPAM_TEXT = "Never install anything from the .example.org website pretending to be the official firmware page, it is fake"
LINK_TEXT = "PSA for new users: look at this guide https://pics.example.net/image/{n} before you do anything else"
BOT_TEXT = "Welcome to the mesh {w}! from Slate Yard Relay"
FOX_TEXT = "@[Someone] so you are openly rude to everyone then{p}"
NORMAL_HOPS = [["4C", "E5"], ["9A", "E5"], ["4C", "7B", "E5"], ["E5"], ["2F", "7B"]]


def _name(r):
    return "".join(r.choice("ABCDEFGHJKLMNPQRSTUVWXYZ0123456789") for _ in range(7)) + r.choice("0123456789")


def make(seed=63):
    """Returns (messages, campaigns): messages in replay.py's shape, each with a kind in m['kind']
    ('spam', 'genuine' or 'cost' for a genuine newcomer behind a repeater a campaign uses, a known cost);
    campaigns maps a campaign name to its first message time."""
    r = random.Random(seed)
    msgs, n = [], [0]

    def add(ts, sender, text, path, kind, campaign=None, mark=True):
        n[0] += 1
        msgs.append({"type": "msg", "ts": ts, "sender": sender, "text": text, "channel": "Public", "path": list(path),
                     "packet": f"rs{n[0]:05d}", "kind": kind, "campaign": campaign,
                     "_label": ("spam" if kind == "spam" else "not_spam") if mark else None})

    # ordinary traffic over three days: each regular chats now and then, in their own language mix
    langs = {REGULARS[0]: "en", REGULARS[1]: "en", REGULARS[2]: "de", REGULARS[3]: "no", REGULARS[4]: "fr", REGULARS[5]: "en"}
    for who in REGULARS:
        t = T0 + r.uniform(0, 600)
        while t < T0 + 3 * DAY:
            text = r.choice(SHORT) if r.random() < 0.08 else _chat(r, langs[who] if r.random() < 0.8 else "en")
            add(t, who, text, r.choice(NORMAL_HOPS), "genuine", mark=r.random() < 0.3)
            t += r.uniform(2.0, 6.0) * HOUR
    # a scheduled notice from one regular, once a day
    for d in range(3):
        add(T0 + d * DAY + 19 * HOUR, "Quarry Pete", "Net tonight at eight on the usual channel, all welcome", ["4C", "E5"], "genuine", mark=False)
    # genuine newcomers on ordinary routes, a day or two in
    for i in range(5):
        t = T0 + DAY * (0.3 + 0.4 * i)
        for line in NEWCOMER_LINES[: 1 + i % 3]:
            add(t, f"Newcomer {chr(65 + i)}{i}", line.format(place=PLACES[(i + 2) % 6], radio=RADIOS[i % 5]), r.choice(NORMAL_HOPS), "genuine")
            t += r.uniform(5, 40) * 60

    camp = {}
    # 1: one text under many new names through one first repeater, two copies each, over forty minutes
    t = T0 + DAY + 10 * HOUR
    camp["text"] = t
    for i in range(14):
        who = _name(r)
        for c in range(2):
            add(t + i * 170 + c * 20, who, SPAM_TEXT + r.choice(["", " .", "!"]), ["F1", r.choice(["B2", "C3", "D4"]), "E5"], "spam", "text")
    # a genuine newcomer starting at that first repeater a little later: a known cost of route holds
    add(t + 3000, "Newcomer Zed", "Hi all, just set up my first node on the hill road, can anyone hear me?", ["F1", "B2", "E5"], "cost")
    # 2: link posts under a few names, wording changed each time
    t = T0 + 2 * DAY + 14 * HOUR
    camp["links"] = t
    for i in range(10):
        add(t + i * 240, _name(r), LINK_TEXT.format(n=r.randint(10 ** 5, 10 ** 6)), ["F2", r.choice(["B2", "C3"]), "E5"], "spam", "links")
    # 3: one name sending the same line again and again
    t = T0 + 2 * DAY + 9 * HOUR
    camp["repeat"] = t
    for i in range(24):
        add(t + i * 200, "Relay Bot Seven", "Roads are icy near the old bridge, take care everyone", ["F3", "E5"], "spam", "repeat")
    # 4: a template under rotating names with one word changed
    t = T0 + DAY + 20 * HOUR
    camp["template"] = t
    words = ["Pixel", "Sausage", "Wren", "Biscuit", "Kestrel", "Nomad", "Pylon", "Ferret", "Quill", "Tern", "Marmot", "Heron"]
    for i, w in enumerate(words * 2):
        add(t + i * 150, _name(r), BOT_TEXT.format(w=w + str(i)), ["F4", r.choice(["B2", "C3", "D4"]), "E5"], "spam", "template")
    msgs.sort(key=lambda m: m["ts"])
    return msgs, camp
