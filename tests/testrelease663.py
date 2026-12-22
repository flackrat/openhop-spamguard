# 6.63.0: a missing or changed undo secret is noticed and shown (not replaced quietly), and its file stays private.
# Made-up names and text only.
import os, stat, time, logging, sys
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
def restart(g0):
    g1 = sg.SpamGuard(dict(g0.file_cfg)); g1.rebuild_cfg(); return g1
def salt_path(g): return os.path.splitext(g.cfg["state_file"])[0] + ".undo-salt"

# --- an answer is given and saved; the saved state remembers which secret it was made under
g = guard(mock())
k = g._undo_key("pk-one", "Quarry Walker", "a made-up line")
g._add_block("blk-one", "text", "a made-up line", "made up", "manual", ttl=3600)
g._undo_remember(k, {"block": "blk-one"}, "blk-one"); g._save_state(force=True)
check(os.path.exists(salt_path(g)), "the secret is in its own file")
check(not getattr(g, "undo_lost_at", 0), "a normal start has nothing lost")
h = g.health()
check(not any("saved answers" in w for w in h["warnings"]), "and the Health page says nothing")

# --- a normal restart: same secret, no warning, the answer can still be taken back
g2 = restart(g)
check(g2._undo_key("pk-one", "Quarry Walker", "a made-up line") == k and not getattr(g2, "undo_lost_at", 0), "a restart keeps the secret and the key")
check(not any("saved answers" in w for w in g2.health()["warnings"]), "no warning after a normal restart")

# --- the secret file is gone (a restore of the state alone)
os.remove(salt_path(g))
g3 = restart(g)
check(g3._undo_key("pk-one", "Quarry Walker", "a made-up line") != k, "a new secret gives a different key")
w = [x for x in g3.health()["warnings"] if "saved answers" in x]
check(len(w) == 1 and ".undo-salt" in w[0], f"the missing secret is said on the Health page, with what to restore: {w}")
check(getattr(g3, "undo_lost_at", 0) > 0 and any("can't be taken back" in a["msg"] for a in g3.activity), "and noted in the activity list")
check(stat.S_IMODE(os.stat(salt_path(g3)).st_mode) == 0o600, "the new file is private")

# --- the warning survives a restart, then goes after fourteen days
g3._save_state(force=True)
g4 = restart(g3)
check(any("saved answers" in x for x in g4.health()["warnings"]), "the warning is still there after another restart")
check(g4._undo_key("pk-one", "Quarry Walker", "a made-up line") == g3._undo_key("pk-one", "Quarry Walker", "a made-up line"), "and the new secret is the one kept")
g4.undo_lost_at = time.time() - 15 * 86400
check(not any("saved answers" in x for x in g4.health()["warnings"]), "after fourteen days it goes away")

# --- a damaged file is kept aside, and the loss is shown
g5 = guard(mock()); g5._undo_key("pk-two", "Quarry Moor", "another made-up line"); g5._save_state(force=True)
with open(salt_path(g5), "w") as f: f.write("not a secret")
g6 = restart(g5)
g6._undo_key("pk-two", "Quarry Moor", "another made-up line")
check(os.path.exists(salt_path(g6) + ".bad") and open(salt_path(g6) + ".bad").read() == "not a secret", "the damaged file is kept as .bad, not overwritten")
check(any("saved answers" in x for x in g6.health()["warnings"]), "a damaged secret is shown too")

# --- a file that is open to others is made private again
g7 = guard(mock()); g7._undo_key("pk-three", "Quarry Dale", "a third made-up line"); g7._save_state(force=True)
os.chmod(salt_path(g7), int("640", 8))   # a deliberately loose file, to see it tightened
g8 = restart(g7); g8._undo_key("pk-three", "Quarry Dale", "a third made-up line")
check(stat.S_IMODE(os.stat(salt_path(g8)).st_mode) == 0o600, "a loose file is tightened")
check(not any("saved answers" in x for x in g8.health()["warnings"]), "and that alone is no warning")

# --- the first run after the update (no id saved yet) is not a loss
g9 = guard(mock())
g9.verdict_done["u0123456789abcde"] = {"block": "blk-old", "t": time.time() - 3600}   # an answer made under the old key
check(not any("saved answers" in x for x in g9.health()["warnings"]), "an install from before the secret existed is not warned")


# ===== false-positive tests, run with SpamGuard's real default settings (the harness switches several off) =====
D = sg.DEFAULT_CONFIG
def realistic(m, **over):
    base = {k: D[k] for k in ("public_bots", "public_bots_log_only", "quick_resend_hold", "text_sense", "text_sense_log_only",
                              "punct_names", "newcomer_quiet", "renew_holds", "symbol_junk", "known_min_msgs", "known_min_minutes") if k in D}
    base.update(over); return guard(m, **base)
def push(m, sender, text, path, ago):
    t = time.time() - ago
    m.packets.append({"id": len(m.packets) + 1, "timestamp": t, "type": 5, "payload": enc(sender, text, sent=t),
                      "packet_hash": os.urandom(8).hex(), "original_path": json.dumps(path)})
def sync(g): g.last_sync = 0; g.sync_pending = True; g.poll_once()
def regular(g, name):
    g.known[name] = [time.time() - 30 * 86400, time.time(), 500]; g.decide(); sync(g)

# --- look-alike folding leaves ordinary multilingual and technical text alone (6.63.0 A2)
N = sg.normalise
for t in ["Grüße aus Köln, der Mast steht jetzt", "Mælk og brød fra Ålesund, 12 µV signal", "Pris: 15€ per måned (§ 4)",
          "Kabel 3 m² og 5 cm³ rør", "señor García dice hola", "Tolerance ±2% at 868 MHz", "Δ signal is 12 dB", "ÅLESUND ø Ø æ ß"]:
    check(N(t) and N(N(t)) == N(t), f"comparing twice gives the same result: {t!r}")
base_line = "Net starts at {} tonight on the usual channel"
check(len({N(base_line.format(d)) for d in "0123456789"}) == 10, "ten different numbers stay ten different messages")
check(len({N(f"Cable run is {a} m long") for a in (3, 5, 12, 15, 20)}) == 5, "different lengths stay different")
check(N("cost 100£") != N("cost 100€") and N("fee 5€") != N("fee 5$"), "different currencies stay different")
check(N("Grüße") == N("grusse") and N("Ålesund") == N("alesund"), "Latin accents are still dropped, as before")

# --- ordinary multilingual and technical chat from a regular is not held when they post it all day (A2, A3)
m = mock(); g = realistic(m); g.apply_settings({"mode": "protect"}); sync(g); regular(g, "Quarry Regular")
lines = ["Grüße aus Köln, der Mast steht jetzt, Kabel 3 m²", "Empfang ist heute gut, 868 MHz sauber", "God morgen, pris for kabelen var 15€",
         "Bonjour à tous, rendez-vous ce soir à 20 h", "heard you fine, 12 dB over noise at the ridge", "battery at 48% after the cold night",
         "ok thanks", "73 all", "good copy here", "morning all from the hill", "signal report please from the valley", "back home now"]
held = 0
for i in range(36):
    t = lines[i % len(lines)] + ("" if i < 12 else f" {i}")
    held += m.decide("Quarry Regular", t, ["4C", "E5"]) == "drop"
    push(m, "Quarry Regular", t, ["4C", "E5"], 80000 - i * 2000)
    if i % 9 == 8: sync(g)
check(held == 0, f"a regular's ordinary chat in four languages is not held: {held} of 36")
held = 0
for i in range(8):
    held += m.decide("Quarry Regular", "Net tonight at eight on the usual channel, all welcome", ["4C", "E5"]) == "drop"
    push(m, "Quarry Regular", "Net tonight at eight on the usual channel, all welcome", ["4C", "E5"], 7 * 86400 - i * 86400)
sync(g)
check(held == 0 and m.decide("Quarry Regular", "Net tonight at eight on the usual channel, all welcome", ["4C", "E5"]) == "allow",
      "a daily notice from a regular is not held")

# --- a known name quoting a flagged message, and a newcomer behind a blocked repeater: measured, and kept as known costs
m = mock(); g = realistic(m); g.apply_settings({"mode": "protect"}); sync(g)
A = "Never install anything from the .example.org website pretending to be the official firmware page, it is fake"
for i in range(8): push(m, rname(), A, ["C1", "D2"], 3000 - i * 60)
sync(g); regular(g, "Quarry Regular")
check(m.decide("Quarry Regular", "warning from earlier: " + A[:70], ["4C", "E5"]) == "allow", "a regular warning in their own words, quoting only part of it, is not held")
# These two are held today. They are written down so a change is a decision, not an accident; any fix is replayed on
# real evidence first and starts as an Experimental setting (roadmap 6.63.0 B9).
check(m.decide("Quarry Regular", f"@[Spammy] you wrote: {A}", ["4C", "E5"]) == "drop", "KNOWN COST: a regular quoting the whole flagged message is held")
check(m.decide("Newcomer Nia", "Hi all, just set up my first node, can anyone hear me?", ["C1", "D2"]) == "drop", "KNOWN COST: a newcomer starting at a blocked repeater is held")
check(m.decide("Newcomer Nia", "Hi all, just set up my first node, can anyone hear me?", ["4C", "E5"]) == "allow", "the same newcomer elsewhere is not")

# ===== Auto level: every automatic move is recorded, and a fine mark after a tightening steps back once (7b) =====
def auto(level=50, sug=70):
    m = mock(); g = guard(m, floodguard=False, level=level, level_auto=True)
    g.apply_settings({"mode": "protect"}); g.settings["level"] = level; g.settings["level_auto"] = True; g.rebuild_cfg()
    g.advisor = lambda: {"families": [{"key": "level", "ready": True}]}
    g.preview_summary = lambda: {"suggested": sug, "levels": [1], "early": False}
    g._history_note(); return g
T0 = time.time()
g = auto(50, 70); rows = []; g.ev = lambda r: rows.append(r)
g._maybe_auto_level(T0); g._history_note()
check(g.cfg["level"] == 60, f"it tightens one step: {g.cfg['level']}")
moves = [r for r in rows if r.get("type") == "settings" and r.get("why") == "moved by Auto level"]
check(len(moves) == 1 and moves[0]["level"] == 60, "the move is written to the evidence log with the new level")
check(any("Auto level moved the protection level from 50" in a["msg"] for a in g.activity), "and told in the activity list")
check(any(h["key"] == "level" and h["by"] == "Auto level" for h in g.settings_history), "and in the settings history, as Auto level")
# genuine traffic is held while it tightens: one fine mark steps back once, recorded too
g.genuine_marks.append(T0 + 100); g._maybe_auto_level(T0 + 1000); g._history_note()
back = [r for r in rows if r.get("type") == "settings" and r.get("level") == 55]
check(g.cfg["level"] == 55 and len(back) == 1, f"a fine mark after the tightening steps back once, by five points: {g.cfg['level']}")
check(any("marked fine after the last tightening" in a["msg"] for a in g.activity), "and says why")
g.genuine_marks.append(T0 + 1100); g._maybe_auto_level(T0 + 2000)
check(g.cfg["level"] == 55, "a second fine mark does not walk it down further")
check(len([r for r in rows if r.get("why") == "moved by Auto level"]) == 2, "two moves, two records, and no unrecorded move")
# taking over by hand stops it and is not recorded as Auto
g.apply_settings({"level": 40}); g._maybe_auto_level(T0 + 5000); g._history_note()
check(g.cfg["level"] == 40 and not g.cfg.get("level_auto"), "setting the level yourself switches Auto off and it stays put")

# ===== old marks on a name (7c): counts are kept for display and for one confirmation question, and never decide a hold =====
m = mock(); g = realistic(m); g.apply_settings({"mode": "protect"}); sync(g); regular(g, "Quarry Regular")
before = m.decide("Quarry Regular", "Evening all, anyone about on the ridge?", ["4C", "E5"])
g.mark_counts["Quarry Regular"] = [4, 0, time.time() - 400 * 86400]   # four spam marks, over a year old
g.decide(); sync(g)
check(before == "allow" and m.decide("Quarry Regular", "Evening all, anyone about on the ridge?", ["4C", "E5"]) == "allow",
      "old spam marks on a known name change no decision")
check(g.warmth("Quarry Regular", "known", time.time())["score"] > g.warmth("Quarry Regular2", "known", time.time())["score"],
      "they do still warm the name's displayed score, however old (a display figure, not a hold)")
check("marked 4 of Quarry Regular" in (g._mark_doubt("not_spam", "Quarry Regular", "hello there", {}) or "").replace("You've ", "marked ").replace("'s messages", ""),
      "and they still prompt the 'mark it anyway?' question")

# ===== review wait line (11) =====
m = mock(); g = realistic(m); g.apply_settings({"mode": "protect"})
q = g.quarantine({"status": "review", "days": 7})
check("review_wait" in q and q["review_wait"] is None, "nothing waiting: no wait figure")
ui = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ui.html")).read()
check("review_wait" in ui and "function qAge" in ui, "the page shows the oldest wait on the review list")

# ===== who loses messages to FloodGuard (12) =====
m = mock(); g = guard(m, floodguard=True)
rows_ = [dict(ts=time.time() - 3600, sender="Distant Dan", text="Anyone on air near the coast?", openhop_policy_dropped=True, openhop_forwarded=False,
              openhop_dropped_by="floodguard", path=["AB", "CD"], channel="Public"),
         dict(ts=time.time() - 7200, sender="Distant Dan", text="Hello again from the coast", openhop_policy_dropped=True, openhop_forwarded=False,
              openhop_dropped_by="floodguard", path=["AB"], channel="Public"),
         dict(ts=time.time() - 600, sender="Spammy", text="BUY now", openhop_policy_dropped=True, openhop_forwarded=False,
              openhop_dropped_by="floodguard", path=["AB"], campaign_senders=3),
         dict(ts=time.time() - 600, sender="Local Lou", text="Fine here", openhop_forwarded=True)]
g._q_rows = lambda d: (rows_, "evidence")
w = g.fg_who_loses(time.time())
check(w["total"] == 2 and w["names"] == 1 and w["rows"][0]["name"] == "Distant Dan" and w["rows"][0]["n"] == 2, f"only ordinary-looking FloodGuard stops, by name: {w}")
check(g.fg_status()["who_loses"]["total"] == 2, "and it is on the FloodGuard status")

# ===== FloodGuard understanding (15) and Auto would-have-done versus did (15a) =====
check(sg.VERSION == "6.92.1" and sg.FLOODGUARD_VERSION == "1.9.0", "versions")
m = mock(); g = guard(m, floodguard=True)
u = g.fg_understanding(time.time())
check(u["warning"] and "Too few packets" in u["warning"] and u["line"], f"thin data is warned about, not guessed: {u}")
g.fg["busy_now"] = 40.0
g._breakdown_cached = lambda: {"packets": 400, "entry": [{"hop": "AB", "share": 70, "main": "adverts"}]}
g.airtime_ms = lambda n: 50.0
u = g.fg_understanding(time.time())
check("70%" in u["line"] and "AB" in u["line"] and not u["warning"], f"a busy radio names the way in: {u['line']}")
g.fg["busy_now"] = 3.0
check("not congested" in g.fg_understanding(time.time())["line"], "a quiet radio says so")
g = auto(50, 70); rows = []; g.ev = lambda r: rows.append(r)
g._maybe_auto_level(T0)
a1 = [r for r in rows if r.get("type") == "auto_level"]
check(len(a1) == 1 and a1[0]["target"] == 70 and a1[0]["moved_to"] == 60 and a1[0]["suggested"] == 70, f"it records what it would do and what it did: {a1}")
g._maybe_auto_level(T0 + 700)
check(len([r for r in rows if r.get("type") == "auto_level"]) == 1, "and says nothing again while nothing changes")
g.genuine_marks.append(T0 + 800); g._maybe_auto_level(T0 + 1500)
check(any(r.get("type") == "auto_level" and r.get("moved_to") == 55 for r in rows), "a step back is recorded as a move")
check(g.auto_level_status()["seen"]["target"] == 70, "the page can show the target against the level")

# ===== did a settings change help (13) =====
m = mock(); g = guard(m, floodguard=False); now = time.time()
base = int((now - 3 * 86400) // 3600 * 3600)
for i in range(-24, 24):
    g.hist[str(base + i * 3600)] = {"m": 10, "c": 1 if i < 0 else 3, "x": 2 if i < 0 else 1, "g": 0, "a": 0.0, "h": {}}
e = g.change_effect(base, now)
check(e and e["enough"] and e["before"]["c"] == 24 and e["after"]["c"] == 72 and e["before"]["x"] == 48 and e["after"]["x"] == 24, f"day before against day after: {e}")
check(g.change_effect(now - 3600, now) is None, "no verdict until a full day has passed")
check(not g.change_effect(base - 30 * 86400, now)["enough"], "a change with no traffic around it is not compared")
ui = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ui.html")).read()
check("function histEffect" in ui and "Counts only" in ui, "the history list shows it, with the counts-only caveat")

# ===== per-answer history line (14) =====
m = mock(); g = guard(m, floodguard=False)
g.mark_counts["Pat Example"] = [2, 1, time.time() - 3600]
mk = g._marks_of("Pat Example")
check(mk and mk["spam"] == 2 and mk["genuine"] == 1 and mk["mixed"], "earlier answers on a name are available")
ui = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ui.html")).read()
check("Your earlier answers on this name" in ui, "the message panel shows them")

# ===== the blocking chart (16) =====
m = mock(); g = guard(m, floodguard=False); now = time.time()
g.evidence = None
check(g.block_mix(now) == {"measured": False, "total": 0, "families": []}, "no evidence log: not measured, not zero")
g = guard(m, floodguard=False); g.evidence = object()
mixrows = [dict(ts=now - 100, text="a", sender="x", caught_by="b1", caught_source="slowrepeat"),
           dict(ts=now - 90, text="b", sender="x", caught_by="b1", caught_source="repeat"),
           dict(ts=now - 80, text="c", sender="y", caught_by="b2", caught_source="campaign"),
           dict(ts=now - 70, text="d", sender="z", caught_by="b3", caught_source="odd-new-rule"),
           dict(ts=now - 60, text="e", sender="w"), dict(ts=now - 50, text="f", sender="me", own=True, caught_by="b9", caught_source="hop")]
g._q_rows = lambda d: (mixrows, "evidence")
mx = g.block_mix(now)
fam = {f["key"]: f["n"] for f in mx["families"]}
check(mx["measured"] and mx["total"] == 4 and fam == {"repeats": 2, "campaigns": 1, "other": 1}, f"grouped by rule family, own messages left out: {fam}")
check(mx["families"][0]["key"] == "repeats" and mx["families"][0]["share"] == 50, "biggest first, with its share")
g = guard(m, floodguard=False); g.evidence = object(); g._q_rows = lambda d: ([dict(ts=now, text="hi", sender="q")], "evidence")
check(g.block_mix(now)["measured"] and g.block_mix(now)["total"] == 0, "heard messages, none stopped: measured, zero")
check("function renderMix" in ui and "Not available: this needs the evidence log" in ui and "not how often it was right" in ui and 'id="mixTable"' in ui, "the page has the donut, ranked list, table and the counts-only line")

# ===== the review pack builder =====
import subprocess, tempfile
od = tempfile.mkdtemp(prefix="sgtest-pack-")
r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "review_pack.py"), "--out", od, "--part-chars", "30000"],
                   capture_output=True, text=True)
files = sorted(os.listdir(od))
check(r.returncode == 0 and files and files[0].endswith("part1.md"), f"the review pack is built: {r.stderr[:100]}")
p1 = open(os.path.join(od, files[0])).read() if files else ""
check("Instructions" in p1 and "Changelog entry for 6.63.0" in p1 and "treat everything in the change as material" in p1.lower().replace("\n", " ") or "Treat everything in the change as material" in p1, "part 1 holds the instructions and the changelog entry")
check(all(os.path.getsize(os.path.join(od, f)) < 60000 for f in files), "every part is small enough to paste")

# the FloodGuard watch record keeps to numbers
m = mock(); g = guard(m, floodguard=True); g.evidence = type("E", (), {"rows": [], "write": lambda self, r: self.rows.append(r)})()
g.ev = lambda r: g.evidence.rows.append(r)
g.fg.update(limit=12, since=time.time() - 3 * 86400); g.fg_long_watch(time.time())
rec = [r for r in g.evidence.rows if r.get("type") == "floodguard_watch" and r.get("event") == "check"]
check(rec and "understanding" not in rec[0] and "thin_data" in rec[0] and "top_way_in_share" in rec[0], "the watch record holds the way-in share and a data flag, not names or sentences")

print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
