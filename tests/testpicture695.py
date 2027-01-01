# 6.95.0, experimental: a picture sent as dozens of coded messages is one thing. Made-up names, codes and data, judged by
# openHop's own engine.
import base64, logging, random
from harness import *
logging.disable(logging.CRITICAL); random.seed(5)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
def piece(i, n=105): return "QX1" + base64.urlsafe_b64encode(bytes([i // 256, i % 256]) + random.randbytes(n)).decode().rstrip("=")
SHORT = ["QX1aB3xY9", "QX1cD5zW2"]
def setup(mode, known=True, chan=None, **kw):
    m = mock(); g = guard(m, floodguard=False, known_min_msgs=3, known_min_minutes=60, picture_texts=mode, hashtag_channels=["#quarrytalk"], evidence_log=True, evidence_dir=os.path.join(TMP, f"pic{PORT[0]}"), **kw); now = time.time()
    if known: g.known["Quarry Ann"] = [now - 20 * 86400, now - 3600, 60]
    go(g); return m, g
def go(g): g.last_sync = 0; g.sync_pending = True; g.poll_once()
def send(m, g, texts, who="Quarry Ann", key=sg.PUBLIC_CHANNEL_KEY, gap=20):
    for i, t in enumerate(texts): m.add(who, t, ["A7", "3D"], ago=(len(texts) - i) * gap, key=key)
    go(g)
P = lambda g: [b for k, b in g.blocks.items() if k.startswith("picture:")]
D = lambda m, who, text, key=sg.PUBLIC_CHANNEL_KEY, path=("A7", "3D"): m.decide(who, text, list(path), key)
check(sg.DEFAULT_CONFIG["picture_texts"] == "off" and sg.META_BY_KEY["picture_texts"]["group"] == "Experimental", "off by default")
for t, want in ((piece(1), "QX1"), ("QX1aB3xY9", "QX1"), ("goodmorning", None), ("hello there all", None), ("https://q.example/aB3xY9aB3xY9aB3xY9aB3xY9aB3xY9", None), ("GOLDENROD", None), ("Q0ABC", None),
                ("The" + "q7Rk" * 12, None), ("Hel" + "x9Yz" * 12, None), ("HNY" + "a1Bc" * 12, None), ("yes" + "a1Bc" * 12, None), ("123" + "a1Bc" * 12, None)):
    check(sg.coded_piece(t) == want, f"coded or not: {t[:30]}")
for known in (True, False):
    m, g = setup("on", known); send(m, g, [piece(i) for i in range(4)])
    check(len(P(g)) == 1 and P(g)[0]["value"] == "QX1" and 3300 < P(g)[0]["expires"] - time.time() <= 3600, f"known {known}: one hold for the picture, for an hour ({[(b['kind'], b['value']) for b in g.blocks.values()]})")
    check(D(m, "Quarry Ann", piece(9)) == "drop" and D(m, "Quarry Ann", SHORT[0]) == "drop", "the rest of it is held, short pieces too")
    check(D(m, "Quarry Ann", "that came out well, see the QX1 shot?") == "allow", "her ordinary messages are not")
    check(D(m, "Quarry Bob", piece(9)) == "allow" or not known, "nor is anyone else")
    check(D(m, "Quarry Ann", piece(9), sg.hashtag_secret("#quarrytalk")) == "allow", "nor another channel")
    check("the rest of a picture Quarry Ann is sending as text" in g.describe(P(g)[0]), "said plainly")
    m.add("Quarry Ann", piece(30), ["A7", "3D"]); go(g); check(g.events[-1].matched and g.events[-1].matched.startswith("picture:"), "the page agrees with openHop")
# what people send that only looks a bit like code
TECH = ["SX1262-868MHz", "RAK4631_repeater", "MeshCore_v1.10.0", "a1b2c3d4e5f6", "T1000E", "ESP32S3", "2Q0ABC-T1000", "73de2Q0ABC", "heltecV3", "GPS+BME280+SSD1306/OLED", "LoRa868SF8", "0x1F2E3D4C5B6A7988", "QX1ABC", "QX1ABC/P", "QX1ABC-9", "firmwareV1x10x0RC2"]
m, g = setup("on"); send(m, g, TECH); check(not P(g), "parts, versions, settings and callsigns, sixteen in a few minutes: nothing held")
m, g = setup("on"); send(m, g, ["QX1ABC", "QX1ABC/P", "QX1ABC-7", "QX1ABCcQcQ", "QX1ABC-9"]); check(not P(g), "nor for someone sending their callsign over and over")
m, g = setup("on"); send(m, g, ["https://q.example/QX1aB3xY9aB3xY9aB3xY9aB3xY9aB3xY9", "https://q.example/QX1zB3xY9aB3xY9aB3xY9aB3xY9aB3xY9", "https://q.example/QX1yB3xY9aB3xY9aB3xY9aB3xY9aB3xY9"]); check(not P(g), "nor for long links")
# someone else using her name: only what comes in their way is held, and never words
for start in ("QX1", "The", "Hel"):
    m, g = setup("on"); send(m, g, [start + piece(i)[3:] for i in range(4)]); check(len(P(g)) == (start == "QX1"), f"coded messages starting {start!r}: held only when no word starts that way")
    for t in ("The gate is open again", "Hello all, back home", "QX1 calling anyone near the quarry", "QX1" + "kP4z" * 12):
        check(D(m, "Quarry Ann", t, path=("55", "12")) == "allow", f"{start!r}: what the real person sends from her own repeater gets through ({t[:12]})")
m, g = setup("on"); m.packets.clear()
for i in range(4): m.add("Quarry Ann", piece(i), [], ago=(4 - i) * 20)
go(g); check(len(P(g)) == 1 and D(m, "Quarry Ann", piece(9), path=()) == "drop" and D(m, "Quarry Ann", piece(9), path=("55",)) == "allow", "heard straight from the sender: held only straight from the sender")
m, g = setup("on"); send(m, g, [piece(i) for i in range(4)])
g.apply_settings({"picture_texts": "off"}); go(g); check(not P(g) and D(m, "Quarry Ann", SHORT[1]) == "allow", "switched off, it goes at once")
for why, texts, kw in (("two pieces", [piece(1), piece(2)], {}), ("codes and callsigns", ["Q0ABC1x", "Q0ABC2y", "Q0ABC3z"], {}), ("too slowly to be one picture", [piece(i) for i in range(4)], {"gap": 700})):
    m, g = setup("on"); send(m, g, texts, **kw); check(not P(g), f"{why}: nothing held")
m, g = setup("on"); g.allow_senders.add("Quarry Ann"); send(m, g, [piece(i) for i in range(4)]); check(not P(g), "a name you trust is left alone")
m, g = setup("on"); g.botsafe_channels.add("#quarrytalk"); send(m, g, [piece(i) for i in range(4)], key=sg.hashtag_secret("#quarrytalk")); check(not P(g), "so is a Bot-safe channel")
m, g = setup("watch"); send(m, g, [piece(i) for i in range(4)]); check(not P(g) and any("is sending a picture" in str(a) for a in g.activity), "watch only: noted, nothing held")
# one Spam answer for the whole picture
def answered(mode):
    m, g = setup(mode, known=False); T = [piece(i) for i in range(5)] + SHORT; send(m, g, T); g.evidence.flush(force=True)
    g.blocks = {k: b for k, b in g.blocks.items() if not k.startswith("picture:")}
    for t in T[:3]: g.give_verdict({"verdict": "spam", "sender": "Quarry Ann", "text": t, "path": "A7>3D", "packet": next(e.packet for e in g.events if e.text == t), "channel": "Public", "status": "letthrough", "confirm": True})
    go(g); return m, g, T
m, g, T = answered("on"); mine = [b for b in g.blocks.values() if b["source"] == "manual"]
check(len(mine) == 1 and mine[0].get("starts"), f"three pieces marked, one block ({[(b['kind'], str(b['value'])[:12]) for b in mine]})")
check(D(m, "Quarry Ann", piece(77)) == "drop" and D(m, "Quarry Ann", "sorry about that") == "allow", "which holds the rest and nothing else of hers")
rows = g.quarantine({"status": "review", "days": 1, "group": False})["rows"]; check(not any(sg.coded_piece(r["text"]) for r in rows), "and no other piece still waits for an answer")
g.give_verdict({"verdict": "none", "sender": "Quarry Ann", "text": T[0], "path": "A7>3D", "packet": next(e.packet for e in g.events if e.text == T[0]), "channel": "Public", "status": "letthrough"})
m, g, T = answered("off"); check(len([b for b in g.blocks.values() if b["source"] == "manual"]) >= 2, "with it off, each answer makes its own block, as before")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
