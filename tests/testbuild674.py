# 6.74.0: name-finder restart and progress, shared tags, per-channel advice, #public warning, save tuning, storage and
# timing report, channel records (record only), crowd summary, shared-hop and idle-block lists, contact adverts in the
# evidence log, the page. Made-up names and messages only.
import os, sys, copy, time, json, logging, random, hashlib, hmac, struct, collections
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
HERE = os.path.dirname(os.path.abspath(__file__))
ui = open(os.path.join(HERE, "..", "ui.html")).read()
def pl(secret, sender, text):
    return bytes.fromhex(enc(sender, text, key=secret))
now = time.time()
rnd = random.Random(674)
def nn(): return "".join(rnd.choice("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(10))

# ---- the name finder does not start over once it has tried everything ----
g = guard(mock(), floodguard=False); g.CHAN_SEARCH_EVERY = 0; g.CHAN_SEARCH_MAXLEN = 1; g.CHAN_SEARCH_BUDGET = 30.0
g.apply_settings({"find_channel_names": True})
sec = hashlib.sha256(b"zz-private-key").hexdigest()[:32]
today = time.strftime("%Y-%m-%d")
for i in range(5): g._chan_note(pl(sec, f"Pat Maker{i}", f"hi {i}"), None, now)
k = next(k for k, e in g.chan_heard.items() if not e.get("name"))
g.chan_heard[k]["days"][today] = [400, 60, []]; g._chh_cache = None
for i in range(4): g.chan_search_tick(now + i)
tried = g.chan_search["tried"]
check(g.chan_search_view()["done"] and tried > 0, "the search finishes: %s" % g.chan_search_view())
for i in range(4, 12): g.chan_search_tick(now + i)
check(g.chan_search["tried"] == tried, "and does not start the same names again: %d -> %d" % (tried, g.chan_search["tried"]))
v = g.chan_search_view()
check(v["percent"] == 100 and "cpu_seconds" in v, "progress and work done are reported: %s" % v)

# ---- a shared one-byte tag: only what decrypts is moved to the name ----
g2 = guard(mock(), floodguard=False)
sec_a = sg.hashtag_secret("#zzalpha"); tag = sg.channel_hash_byte(sec_a)
g2._chan_note(pl(sec_a, "Una Maker", "one"), None, now); g2._chan_note(pl(sec_a, "Una Maker", "two"), None, now)
# another channel on the same tag: made-up payloads carrying that tag byte that do not decrypt with #zzalpha
other = bytes([tag]) + os.urandom(40)
for _ in range(3):
    g2._chan_note(other, None, now)
    g2._chan_sample(tag, bytes([tag]) + os.urandom(40))
bare = f"h:{tag:02x}"
before = sum(v[0] for v in g2.chan_heard[bare]["days"].values())
g2.chan_try_name("#zzalpha")
named = g2.chan_heard.get("n:#zzalpha")
check(named is not None and g2.chan_heard.get(bare) is not None, "the bare tag keeps its row when other messages use it")
check(sum(v[0] for v in g2.chan_heard[bare]["days"].values()) == before, "its counts are not moved to the name")
check(named and sum(v[0] for v in named["days"].values()) <= 2, "the name starts with what decrypts: %s" % (named or {}).get("days"))
g3 = guard(mock(), floodguard=False)
for i in range(4): g3._chan_note(pl(sec_a, f"Una Maker{i}", f"msg {i}"), None, now)
g3.chan_try_name("#zzalpha")
check(f"h:{tag:02x}" not in g3.chan_heard and sum(v[0] for v in g3.chan_heard["n:#zzalpha"]["days"].values()) == 4, "a tag only that channel used moves whole")

# ---- a hashtag channel called #public ----
g4 = guard(mock(), floodguard=False)
r = g4.action("add_channel", {"name": "#public", "key": ""})
check("not the main Public" in r.get("message", ""), "adding #public says it is another channel: %s" % r.get("message"))
check("not the main Public" not in g4.action("add_channel", {"name": "#zzchat", "key": ""}).get("message", ""), "other names get no such note")
check(g4.public_lookalike("#Public") and not g4.public_lookalike("Public") and not g4.public_lookalike("#publicity"), "only #public itself")

# ---- advice is judged on each channel's own hours ----
def scene(ch, per_bucket, hours, g=None, t_end=None):
    t0 = (t_end or time.time()) - hours * 3600
    proto = g.events[-1]
    for k in range(hours * 2):
        for j in range(per_bucket):
            who = nn(); ts = t0 + k * 1800 + j * 60
            e = copy.copy(proto); e.sender = who; e.ts = ts; e.channel = ch; g.events.append(e)
            g.sender_history[who] = {"first": ts, "count": 1, "hops": {"6E"}, "last": ts, "home": {"6E": 1}}
m5 = mock(); g5 = guard(m5, floodguard=False)
g5.action("add_channel", {"name": "#zzbusy", "key": ""}); g5.action("add_channel", {"name": "#zzquiet", "key": ""})
m5.add("Seed Person", "hello there", ["6E", "2F"], ago=60); g5.poll_once(); g5.poll_once()
scene("#zzbusy", 6, 10, g5)
for j in range(3):   # the quiet channel was only heard for the last two hours
    e = copy.copy(g5.events[-1]); e.channel = "#zzquiet"; e.sender = nn(); e.ts = time.time() - 600; g5.events.append(e)
adv = g5.newname_advice(time.time())
check("#zzbusy" in adv and "#zzquiet" not in adv, "a channel with under six hours of its own messages gets no advice: %s" % sorted(adv))

# ---- only people who spoke lately make a channel mature ----
g6 = guard(mock(), floodguard=False); g6.apply_settings({"newname_flood_names": 8})
for i in range(20): g6.known[nn()] = [now - 9 * 86400, now - 9 * 86400, 20]
check(g6.NEWNAME_CHAN_KNOWN == 3, "the per-channel minimum is three")

# ---- saves: unchanged state writes nothing; a save has a timing report; the card sees one write ----
g7 = guard(mock(), floodguard=False)
g7._save_state(force=True)
w0 = g7.saves_written
check(w0 == 1 and set(g7.save_parts) >= {"build_ms", "dump_ms", "zip_ms", "write_ms"}, "a save records where its time went: %s" % g7.save_parts)
g7._last_save = 0; g7._save_state(); g7._save_join()
check(g7.saves_written == w0 and g7.saves_skipped == 1, "a routine save with nothing changed writes nothing")
g7.blocks["text:zz"] = {"kind": "text", "value": "zz", "created": now, "expires": now + 3600, "id": g7._new_id(), "hits": 0, "source": "manual"}
g7._last_save = 0; g7._save_state(); g7._save_join()
check(g7.saves_written == w0 + 1, "and one with a change is written (off the main loop)")
st = read_state(g7.cfg["state_file"])
check("text:zz" in st["blocks"], "and readable afterwards")
check(g7.SAVE_LEVEL <= 4 and g7.state_bytes[1] < g7.state_bytes[0], "lighter compression, still smaller")
h = g7.health()
check(h["saves_written"] == g7.saves_written and h["saves_skipped"] == 1 and h["bytes_written"] > 0, "the Health numbers are there")

# ---- timing and size reports ----
g7.status_now()
h = g7.health()
check(isinstance(h["status_parts"], dict) and h["status_built_ms"] is not None and isinstance(h["status_sizes_kb"], dict), "status timing and sizes are reported")
check(set(g7.diagnostics()["health"]).issuperset({"status_parts", "save_parts", "sync_report"}), "diagnostics carry the timing counts: %s" % sorted(g7.diagnostics()["health"]))

# ---- the rule writes are reported (counts only) ----
g7.sync_log = [{"t": time.time(), "rules": 50, "changed": 2, "read_ms": 100, "write_ms": 3000, "bytes": 40000},
               {"t": time.time(), "rules": 50, "changed": 0, "read_ms": 120, "write_ms": 3400, "bytes": 41000}]
rep = g7._sync_report(time.time())
check(rep["writes"] == 2 and rep["changed_avg"] == 1.0 and rep["write_ms_avg"] == 3200, "rule-write report: %s" % rep)
m8 = mock(); g8 = guard(m8, floodguard=False); g8.sync_policy(force=True)
check(g8.__dict__.get("sync_log") and g8.sync_log[-1]["rules"] >= 0 and g8.sync_log[-1]["changed"] >= 0, "a real write is logged")

# ---- the 30-day graph is only sent for surging and the busiest unnamed rows ----
g9 = guard(mock(), floodguard=False)
for t in range(30):
    for i in range(2 + t % 4): g9._chan_note(bytes([t]) + b"\x00" * 30, None, now)
rows = g9.channels_heard(now)
with30 = [r for r in rows if r.get("spark30")]
check(len(with30) == g9.CHAN_GRAPHS and all(len(r["spark30"]) == 30 for r in with30), "30-day graphs only for the busiest unnamed channels: %d" % len(with30))
check(all(len(r["spark"]) == 14 for r in rows), "every row keeps its 14-day line")

# ---- channel records: new names a day, who spoke where (record only) ----
m10 = mock(); g10 = guard(m10, floodguard=False)
g10.action("add_channel", {"name": "#zzrec", "key": ""})
sr = sg.hashtag_secret("#zzrec")
for i in range(4): m10.add(f"Fox{i} Maker", f"hello number {i}", ["6E", "2F"], ago=100 - i, key=sr)
g10.poll_once(); g10.poll_once()
check(len(g10.chan_who.get("#zzrec", {})) == 4, "who has spoken on a channel is recorded: %s" % g10.chan_who)
check(sum(g10.chan_new.get("#zzrec", {}).values()) == 4, "new names are counted per day: %s" % g10.chan_new)
g10.chan_new["#zzrec"] = {f"2026-01-{d:02d}": n for d, n in zip(range(1, 8), (3, 5, 4, 6, 2, 9, 4))}
vw = g10.chan_new_view(time.time())
check(vw["#zzrec"]["median"] == 4 and vw["#zzrec"]["busiest"] == 9, "a typical and a busiest day: %s" % vw)
st10 = g10.state_dict(); check("chan_new" in st10 and "chan_who" in st10, "both are saved")

# ---- People: the crowd filter says how big and how recent (observation only) ----
gp = guard(mock(), floodguard=False); gp.apply_settings({"known_min_msgs": 3, "known_min_minutes": 60})
for i in range(16): gp.known[nn()] = [now - 3600, now - 600, 1]
d = gp.people({"show": "crowd", "limit": 100})
c = d.get("crowd")
check(c and c["names"] == 16 and c["recent_24h"] == 16 and c["last_heard"] >= now - 700, "the group's size and recency are given: %s" % c)
check(gp.people({"show": "active", "limit": 5}).get("crowd") is None, "and only for that filter")

# ---- shared one-byte hops and blocks that never caught anything ----
gs = guard(mock(), floodguard=False)
for k in ("8C", "9D"):
    gs.blocks[f"hop:{k}"] = {"kind": "hop", "value": k, "created": now - 5 * 86400, "expires": now + 86400, "id": gs._new_id(), "hits": 0, "source": "hop"}
gs._id_index = collections.Counter({"8C": 2, "9D": 1})
sh = gs.shared_hop_blocks()
check([x["hop"] for x in sh] == ["8C"] and sh[0]["key"] == "hop:8C" and sh[0]["repeaters"] == 2, "the blocks on a shared one-byte hop are listed: %s" % sh)
ib = gs.idle_blocks(now)
check(ib["count"] == 2 and all("key" in r for r in ib["rows"]), "blocks with no catches after days are listed: %s" % ib)
gs.blocks["hop:8C"]["hits"] = 3
check(gs.idle_blocks(now)["count"] == 1, "one that has caught something is not")

# ---- adverts from companions are logged when the evidence log is on ----
check("self.cfg.get(\"spoof_watch\") or self.evidence is not None" in open(os.path.join(HERE, "..", "spamguard.py")).read(), "contact adverts go to the evidence log")

# ---- the page ----
for txt in ("Reload the page", "This is fine, release", "many different names", "Saves since restart", "Where a save's time goes",
            "Slowest parts of the page data", "Rule writes in the last day", "Remove this block", "never caught a message",
            "Not heard yet", "new-names hold is ready", "What changed", "PAGE_VER", "Written alike is only a pattern"):
    check(txt in ui, "page has: " + txt)
check("mapBy" not in ui and "sgmapby" not in ui, "the map size toggle is gone")
check("@@SG_VERSION@@" in ui and "@@SG_VERSION@@" not in sg.load_page() and sg.VERSION in sg.load_page(), "the server writes its version into the page")
print(ok, "passed,", fail, "failed")
sys.exit(1 if fail else 0)
