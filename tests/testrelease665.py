# 6.65.0: fixes from the 6.64.0 review (newcomer relief needs two messages by another way in, candidate evidence is matched
# by public key, the settling rule survives a restart, undo secret on Health), repeater location notes, the quality
# report, a backup of your answers, the experimental route narrowing and the strict replay option. Made-up names only.
import os, sys, time, logging, tempfile, json
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
HERE = os.path.dirname(os.path.abspath(__file__))
now = time.time()

check(sg.VERSION == "6.67.0", f"version is 6.67.0 ({sg.VERSION})")

# --- candidate evidence is matched by public key, never by display name
g = guard(mock())
k1, k2 = "AB" + "1" * 62, "AB" + "2" * 62
for k in (k1, k2): g.node_ids[k] = now - 100; g.node_first[k] = now - 5 * 86400
g.repeaters = {"ts": now, "list": [{"key": k1, "name": "Twin Hill", "seen": now, "lat": 39.0, "lon": -96.8},
                                   {"key": k2, "name": "Twin Hill", "seen": now, "lat": 39.3, "lon": -96.9}]}
g._rep_idx = None
g.adv_neighbours = lambda: {"nb": {k1: {"ZZ"}}, "pairs": set()}
cc = g.code_check("AB", ["ZZ"])
nx = {c["lat"]: c["next"] for c in cc["cands"]}
check(nx == {39.0: True, 39.3: False}, f"two repeaters with one name: only the one with the evidence is marked ({nx})")
check(all("key" not in n for n in cc["next_to"]), "the page's copy of next_to carries names only")
check(sorted(c["tail"] for c in cc["cands"]) == ["111111", "222222"], "two repeaters with one name carry different short key tails")

# --- location notes: bounded, kept across a restart, steady or moved, never naming a source
g = guard(mock()); K = "EF" + "3" * 62
rows = [{"pubkey": K, "latitude": 39.0, "longitude": -96.8, "last_seen": now - 5 * 86400}]
g._note_positions(rows)
n = g.location_note(K, now)
check(n and n["state"] == "steady" and n["days"] == 5, f"steady for days: {n}")
g._note_positions([{"pubkey": K, "latitude": 39.0001, "longitude": -96.8, "last_seen": now - 3600}])
check(len(g.pos_hist[K]) == 1, "a shift of a few metres is not a new place")
g._note_positions([{"pubkey": K, "latitude": 40.2, "longitude": -96.8, "last_seen": now - 600}])
n = g.location_note(K, now)
check(n and n["state"] == "moved" and n["km"] > 100 and n["from"] < n["ts"], f"moved, with both dates: {n}")
for i in range(6):
    g._note_positions([{"pubkey": K, "latitude": 41 + i, "longitude": -96.8, "last_seen": now - 500 + i}])
check(len(g.pos_hist[K]) <= 3, "at most three places are kept")
check(g.location_note("NOPE", now) is None, "no note when nothing is known")
sd = g.state_dict()
g2 = guard(mock()); g2._apply_state(json.loads(json.dumps(sd)))
check(g2.pos_hist.get(K) == g.pos_hist.get(K), "positions survive a restart")
check(sg.SpamGuard.POS_MOVED_KM >= 1, "a move needs a real distance")

# --- the settling rule survives a restart (when each repeater was first heard is kept)
g = guard(mock()); g.node_first["AA" + "9" * 62] = now - 3 * 86400
g2 = guard(mock()); g2._apply_state(json.loads(json.dumps(g.state_dict())))
check(g2.node_first.get("AA" + "9" * 62) and now - g2.node_first["AA" + "9" * 62] > 2 * 86400, "first-heard times survive a restart")
g2.node_ids["AA" + "9" * 62] = now - 60
g2.repeaters = {"ts": now, "list": []}; g2._rep_idx = None
check(g2.code_share("AA", settled=True)["others"] == 1, "so an old repeater heard again after a restart still counts for blocking")
bad = guard(mock()); st = g.state_dict(); st["node_first"] = {"x": "no", "y": -5, "z": now + 99999, "w": True}
bad._apply_state(json.loads(json.dumps(st)))
check(bad.node_first == {}, "damaged first-heard records are ignored")

# --- Health says whether the undo secret is saved, as a field and not only as words
h = guard(mock()).health()
check(isinstance(h.get("undo_secret"), dict) and "saved" in h["undo_secret"], "Health has the undo field")

# --- the experimental narrowing: off by default, ranks evidence, never names a source or touches blocks
check(sg.DEFAULT_CONFIG["route_narrowing"] is False, "narrowing is off by default")
def amb(on):
    g = guard(mock()); g.apply_settings({"route_narrowing": on})
    cc = {"verdict": "next", "next_to": [{"name": "A", "confirmed": False}, {"name": "B", "confirmed": False}], "same": 3,
          "names": ["A", "B", "C"], "cands_total": 3,
          "cands": [{"name": "C", "lat": 39.0, "lon": -96.8, "next": False, "first_heard": now - 60, "loc": None},
                    {"name": "A", "lat": 39.1, "lon": -96.7, "next": True, "first_heard": now - 9 * 86400, "loc": {"state": "steady", "days": 9, "ts": now - 9 * 86400}},
                    {"name": "B", "lat": 39.2, "lon": -96.6, "next": True, "first_heard": now - 9 * 86400, "loc": None}]}
    g.code_check = lambda code, secs: cc
    g.code_share = lambda *a, **k: {"others": 2, "unlocated": 0}
    before = len(g.blocks)
    at = g.attribution({"code": "AB", "kind": "id", "exact": 5, "d7": 5, "shared": {"others": 2}, "last": now - 3600, "key": "K" * 64}, ["ZZ"])
    return at, before == len(g.blocks)
off, same = amb(False); on, same2 = amb(True)
check(off["state"] == "ambiguous" and "narrowed" not in off and not any("signs" in c for c in off["cands"]), "off: no ranking")
check(on["state"] == "ambiguous" and [c["name"] for c in on["cands"]] == ["A", "B", "C"], f"on: possible repeaters ordered by support: {[c['name'] for c in on['cands']]}")
check(on["narrowed"] is False or on["narrowed"] is True, "on: says whether one stands out")
check(on["cands"][0]["signs"] == ["seen next to the repeaters the spam was handed to", "heard here before the spam"], f"on: signs listed: {on['cands'][0]['signs']}")
check(not any("location" in x for c in on["cands"] for x in c["signs"]), "an advertised position is never counted as route support")
check(on["cands"][2]["signs"] == [], "a repeater first heard after the spam with no other sign has none")
check(same and same2, "narrowing changes no block")
check("source" not in on and on["state"] != "confirmed", "narrowing never turns an ambiguous place into a named source")

# --- experimental: a copied name's hold also asks for as many hops as the copies had (off by default)
check(sg.DEFAULT_CONFIG["copy_far_only"] is False, "the hop floor is off by default")
def floor(on):
    g = guard(mock()); g.apply_settings({"copy_far_only": on})
    g._add_block("imposter:t1", "imposter", "BB", "Copied name", "spoof", channel="Public", ttl=3600, extra={"who": "Real Person", "min_hops": 9})
    far = sg.Event(now, ["BB", "5D", "82", "A6", "B7", "91", "DE", "3C", "AB"], "Real Person", "x", "Public"); far.first_hop = "BB"
    short = sg.Event(now, ["07", "BB", "C9"], "Real Person", "y", "Public"); short.first_hop = "07"
    other = sg.Event(now, ["07", "C9", "11"], "Real Person", "z", "Public"); other.first_hop = "07"
    b = g.blocks["imposter:t1"]
    return g, b, g.block_matches(b, far), g.block_matches(b, short), g.block_matches(b, other)
g, b, f_far, f_short, f_other = floor(True)
check(f_far and not f_short and not f_other, f"on: the copy's long route is held, a short route through the same repeater is not: {f_far, f_short, f_other}")
check(any(c.get("field") == "hop_count" and c.get("op") == "gte" and c.get("value") == 9 for r in g.build_rules() if "imposter:t1" in str(r.get("name")) for c in (r.get("if") or {}).get("all", [])), "on: the rule asks for the hop count")
g._add_block("imposter:t1", "imposter", "BB", "Copied name", "spoof", channel="Public", ttl=3600, extra={"who": "Real Person", "min_hops": 6})
check(g.blocks["imposter:t1"]["min_hops"] == 6, "a copy with fewer hops lowers the limit")
g._add_block("imposter:t1", "imposter", "BB", "Copied name", "spoof", channel="Public", ttl=3600, extra={"who": "Real Person", "min_hops": 12})
check(g.blocks["imposter:t1"]["min_hops"] == 6, "a copy with more hops never raises it")
g3 = guard(mock()); g3.apply_settings({"copy_far_only": True});
g3._add_block("imposter:t2", "imposter", "BB", "Copied name", "spoof", channel="Public", ttl=3600, extra={"who": "Real Person", "min_hops": 7})
saved = json.loads(json.dumps(g3.state_dict()))
g4 = guard(mock()); g4.apply_settings({"copy_far_only": True}); g4._apply_state(saved)
check(g4.blocks["imposter:t2"].get("min_hops") == 7, "the hop floor survives a restart")
check("7 or more hops" in g4.describe(g4.blocks["imposter:t2"]), f"the hold says what the floor is: {g4.describe(g4.blocks['imposter:t2'])}")
g2, b2, o_far, o_short, o_other = floor(False)
check(o_far and o_short and not o_other, f"off: any route through the repeater is held as before: {o_far, o_short, o_other}")
check(not any(c.get("field") == "hop_count" for r in g2.build_rules() if "imposter:t1" in str(r.get("name")) for c in (r.get("if") or {}).get("all", [])), "off: the rule has no hop count")

# --- 6.65.1: a unique code is confirmed only with a repeater seen next to the one after it; a steady spell starts again after a move
def uniq(verdict):
    g = guard(mock())
    g.code_check = lambda code, secs: {"verdict": verdict, "next_to": [{"name": "A", "confirmed": False}] if verdict == "next" else [], "next_keys": ["K" * 64] if verdict == "next" else [], "same": 1, "names": ["A"], "cands": [], "cands_total": 1}
    g.code_share = lambda *a, **k: {"others": 0, "unlocated": 0}
    return g.attribution({"code": "AB", "kind": "id", "exact": 5, "d7": 5, "shared": {"others": 0}, "last": now - 3600, "key": "K" * 64}, ["ZZ"])
check(uniq("next")["state"] == "confirmed", "one repeater, none competing, and the next one agrees: confirmed")
for v in ("unknown", "made_up", "unlisted"):
    check(uniq(v)["state"] == "unresolved", f"one repeater, none competing, nothing next to it ({v}): not confirmed")
g = guard(mock()); K2 = "EF" + "4" * 62
g.pos_hist[K2] = [[now - 400 * 86400, 39.0, -96.8], [now - 20 * 86400, 40.2, -96.8], [now - 10 * 86400, 40.205, -96.8]]
n = g.location_note(K2, now)
check(n and n["state"] == "steady" and n["days"] == 20, f"a steady spell counts from the move, not from the first place: {n}")
g.pos_hist[K2] = [[now - 400 * 86400, 39.0, -96.8], [now - 3 * 86400, 40.2, -96.8]]
n = g.location_note(K2, now)
check(n and n["state"] == "moved" and n["km"] > 100, f"a move just made is reported as a move: {n}")

# --- 6.65.1: "first heard after the spam" is measured from when the spam first came this way; key tails grow until they tell keys apart
def late_for(first_heard):
    g = guard(mock())
    cc = {"verdict": "next", "next_to": [{"name": "A", "confirmed": False}, {"name": "B", "confirmed": False}], "same": 2, "names": ["A", "B"], "cands_total": 2,
          "cands": [{"name": "A", "lat": None, "lon": None, "next": True, "first_heard": first_heard, "loc": None},
                    {"name": "B", "lat": None, "lon": None, "next": True, "first_heard": now - 30 * 86400, "loc": None}]}
    g.code_check = lambda code, secs: cc
    g.code_share = lambda *a, **k: {"others": 1, "unlocated": 0}
    at = g.attribution({"code": "AB", "kind": "id", "exact": 5, "d7": 5, "shared": {"others": 1}, "first": now - 5 * 86400, "last": now - 3600, "key": "K" * 64}, ["ZZ"])
    return {c["name"]: c["late"] for c in at["cands"]}
lt = late_for(now - 2 * 86400)
check(lt == {"A": True, "B": False}, f"a repeater first heard after the spam began, though before it last came, is marked late: {lt}")
check(late_for(now - 9 * 86400)["A"] is False, "a repeater heard before the spam began is not late")
g = guard(mock())
ka, kb = "AB" + "1" * 56 + "ABCDEF", "AB" + "2" * 52 + "99" + "ABCDEF"
for k in (ka, kb): g.node_ids[k] = now - 100
g.adv_neighbours = lambda: {"nb": {}, "pairs": set()}
tails = [c["tail"] for c in g.code_check("AB", ["ZZ"])["cands"]]
check(len(tails) == 2 and len(set(tails)) == 2, f"two keys that end the same still get different tails: {tails}")

# --- the quality report counts only what you answered, and says it is a floor
g = guard(mock()); g.evidence = None
def ev(sender, text, caught=None, kind=None, t=0):
    e = sg.Event(now - 1000 + t, ["C4", "9D"], sender, text, "Public"); e.first_hop = "C4"; e.matched = caught
    if caught: g.blocks[caught] = {"kind": kind, "value": "x", "source": "auto", "created": now - 5000, "expires": now + 5000}
    g.events.append(e); return e
ev("Spam One", "buy my thing now please", t=0)
ev("Spam One", "buy my thing now please again", caught="b1", kind="text", t=10)
ev("Fine Person", "is the track open", caught="b1", kind="text", t=20)
ev("Other", "hello all", t=30)
g.labels["Spam One|buy my thing now please"] = "spam"
g.labels["Fine Person|is the track open"] = "not_spam"
g.labels["Spam One|buy my thing now please again"] = "spam"
q = g.quality_report()
check(q["read"] == 4 and q["caught"] == 2, f"read and caught: {q}")
check(q["missed"] == 1 and q["wrongly_held"] == 1 and q["through_before_first_catch"] == 1, f"missed, wrongly held, got through first: {q}")
check(q["answered"] == {"spam": 2, "not_spam": 1} and q["families"][0]["kind"] == "text" and q["families"][0]["genuine"] == 1, f"answers by family: {q}")
check('"quality": self.quality_report()' in open(os.path.join(HERE, "..", "spamguard.py")).read(), "the page status carries the report")

# --- a backup of your answers: round trip, adds only, secret restored only when lost
d = tempfile.mkdtemp(prefix="sg-bk-")
a = guard(mock(), state_file=os.path.join(d, "a.json")); a.labels["Name One|some words"] = "spam"; a.label_at["Name One|some words"] = now - 500
a.verdict_done["uabc"] = {"t": now - 100, "block": "text:x"}
_ = a.undo_salt
bk = a.export_backup()
check(bk["format"] == "spamguard-backup" and len(bk["undo_salt"]) == 32 and bk["answers"] == {"Name One|some words": "spam"} and "uabc" in bk["undo"], "the backup has the format, secret, answers and records")
b = guard(mock(), state_file=os.path.join(d, "b.json")); b.labels["Name One|some words"] = "not_spam"
r = b.import_backup(json.loads(json.dumps(bk)))
check(b.labels["Name One|some words"] == "not_spam" and r["answers_added"] == 0, "importing never replaces an answer you already have")
check(r["records_added"] == 1 and "uabc" in b.verdict_done, "the record of what an answer did is added")
check(r["secret"] == "kept", "a working secret is never replaced")
c = guard(mock(), state_file=os.path.join(d, "c.json")); c.undo_lost_at = now - 60
r = c.import_backup(json.loads(json.dumps(bk)))
check(r["secret"] == "restored" and c.undo_salt.hex() == bk["undo_salt"] and not c.undo_lost_at, "a lost secret is restored")
for bad_data in ({}, {"format": "other"}, {"format": "spamguard-backup", "version": 9}, {"format": "spamguard-backup", "version": 1, "answers": []},
                 {"format": "spamguard-backup", "version": 1, "answers": {str(i): "spam" for i in range(5000)}}):
    try: guard(mock()).import_backup(bad_data); check(False, f"refused: {str(bad_data)[:40]}")
    except ValueError: check(True, "bad backup refused")
e = guard(mock()); e.import_backup({"format": "spamguard-backup", "version": 1, "answers": {"x|y": "maybe", "p|q": "spam", 5: "spam"}, "undo_salt": "zz"})
check(list(e.labels) == ["p|q"], "only real answers are taken from a backup")

# --- strict replay: answers that differ between files are left out
import replay
d2 = tempfile.mkdtemp(prefix="sg-rp-")
def wr(name, lab):
    p = os.path.join(d2, name)
    with open(p, "w") as f:
        f.write(json.dumps({"type": "msg", "ts": now, "sender": "N", "text": "hello hello hello", "path": ["C4"], "channel": "Public", "packet": "p1"}) + "\n")
        f.write(json.dumps({"type": "label", "ts": now + 1, "label": lab, "sender": "N", "text": "hello hello hello", "packet": "p1"}) + "\n")
    return p
p1, p2 = wr("a.jsonl", "spam"), wr("b.jsonl", "not_spam")
_m, labs, *_r = replay.load_all([p1, p2]); check(len(replay.load_all.collisions) >= 1 and labs, "default: the later file wins and the clash is counted")
_m, labs, *_r = replay.load_all([p1, p2], strict=True); check(not labs, f"strict: a clashing answer is left out ({labs})")

# --- a stale or future undo record in a backup is not taken
st = guard(mock(), state_file=os.path.join(d, "s.json"))
st.import_backup({"format": "spamguard-backup", "version": 1, "answers": {}, "undo": {"old": {"t": now - 90 * 86400, "block": "x"}, "fut": {"t": now + 9999, "block": "x"}}})
check(not st.verdict_done, "old and future records are not taken")
ui0 = open(os.path.join(HERE, "..", "ui.html")).read()
check("key ends" in open(os.path.join(HERE, "..", "ui.html")).read(), "the card shows a key tail when names collide")
check("Advertised positions are not proof" in ui0 and "Advertised location steady" in ui0, "location notes say advertised and give both dates")

# --- incident: answers on these messages are kept apart from answers on the same names elsewhere
ui = open(os.path.join(HERE, "..", "ui.html")).read()
check("incident_here" in open(os.path.join(HERE, "..", "spamguard.py")).read() and "Answered on these messages" in ui, "the incident screen separates answers here from answers elsewhere")
check("bkExport" in ui and "backup_import" in ui and "keep it private" in ui, "the page has the backup controls and says to keep the file private")
check("qualSec" in ui and "is a floor" in ui, "the page labels the quality figures as floors")

print(f"{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
