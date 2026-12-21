# 6.75.0: one writer at a time, a stale copy never replaces a newer one, a stuck card never stalls the checking loop,
# interrupted and damaged saves recover the right copy, a burst of changes ends with the latest state on the card,
# old channel names are forgotten (also after a restart), the rule-write baseline, advice sample size.
# Made-up names only.
import os, sys, time, json, logging, threading, gzip, shutil
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
now = time.time()
def mk(**o):
    g = guard(mock(), floodguard=False, **o); return g
def reload(g):
    return sg.SpamGuard(dict(g.file_cfg))
def block(g, k):
    g.blocks[k] = {"kind": "text", "value": k, "created": now, "expires": now + 3600, "id": g._new_id(), "hits": 0, "source": "manual"}

# ---- a stuck card never holds up the checking loop ----
g = mk(); g._save_state(force=True); g._save_join()
gate = threading.Event(); entered = threading.Event()
real_comp = gzip.compress
def slow(raw, *a, **k):
    entered.set(); gate.wait(20); return real_comp(raw, *a, **k)
block(g, "text:zz1"); g._last_save = 0; g._important = True
gzip.compress = slow
try:
    g._save_state()                                  # starts a write that sticks
    check(entered.wait(5), "the first write is under way")
    block(g, "text:zz2"); g._last_save = 0; g._important = True
    t0 = time.monotonic(); g._save_state(); g._save_state(force=True)
    took = time.monotonic() - t0
    check(took < 1.0, "later saves do not wait for the stuck one: %.2fs" % took)
    check(getattr(g, "saves_deferred", 0) >= 2 and g._important, "they are put off and the change stays waiting")
    check(g.status_now() is not None, "the page and checks still answer while the card is stuck")
    check(g._save_thread.is_alive(), "and only one writer exists")
finally:
    gate.set(); gzip.compress = real_comp
g._save_join()
g._last_save = 0; g._save_state(); g._save_join()
st = read_state(g.cfg["state_file"])
check("text:zz1" in st["blocks"] and "text:zz2" in st["blocks"], "once the card is free the next copy holds everything")

# ---- an older copy never replaces a newer one ----
g2 = mk(); g2._save_state(force=True); block(g2, "text:newer"); g2._save_state(force=True)
seq_new = g2._written_seq
g2._write_state(g2.cfg["state_file"] + ".gz", json.dumps({"save_seq": seq_new - 1, "blocks": {}}).encode(), b"x", {}, False, now, 0.0, seq_new - 1)
st = read_state(g2.cfg["state_file"])
check("text:newer" in st["blocks"] and g2.saves_stale == 1, "a late older copy is dropped")

# ---- two writers at once never overlap, and the newest wins ----
g3 = mk(); inside = [0]; peak = [0]; lk = threading.Lock()
def counted(raw, *a, **k):
    with lk:
        inside[0] += 1; peak[0] = max(peak[0], inside[0])
    time.sleep(0.15)
    r = real_comp(raw, *a, **k)
    with lk: inside[0] -= 1
    return r
gzip.compress = counted
try:
    path = g3.cfg["state_file"] + ".gz"
    ths = []
    for sq in (3, 1, 2):
        raw = json.dumps({"version": sg.VERSION, "state_schema": sg.STATE_SCHEMA, "save_seq": sq, "blocks": {}, "marker": sq}).encode()
        ths.append(threading.Thread(target=g3._write_state, args=(path, raw, b"d", {}, False, now, 0.0, sq)))
    for t in ths: t.start()
    for t in ths: t.join(10)
finally:
    gzip.compress = real_comp
check(peak[0] == 1, "never more than one writer at a time: %d" % peak[0])
check(sg.read_state_file(path).get("marker") == 3, "the highest save number is what stays on the card")
check(not [f for f in os.listdir(os.path.dirname(path)) if f.startswith(os.path.basename(path)) and f.endswith(".tmp")], "no temporary files left")

# ---- an interrupted save, then a restart ----
g4 = mk(); block(g4, "text:good"); g4._save_state(force=True)
path4 = g4.cfg["state_file"] + ".gz"
with open(path4 + ".99.tmp", "wb") as f: f.write(b"\x1f\x8b half written")          # a write stopped part way
g5 = reload(g4)
check("text:good" in g5.blocks, "a half-written temporary file is never read as the state")
block(g5, "text:more"); g5._save_state(force=True)
check(not os.path.exists(path4 + ".99.tmp"), "and it is cleared by the next save")

# ---- which copy wins, every case ----
def fresh(mark):
    x = mk(); block(x, mark); x._save_state(force=True); block(x, mark + "2"); x._save_state(force=True); return x
a = fresh("text:a"); pa = a.cfg["state_file"] + ".gz"
check(sg.state_order(a.cfg["state_file"])[0] == pa, "valid primary and valid backup: the primary (newer) wins")
r = reload(a); check("text:a2" in r.blocks, "and holds the latest")
open(pa, "wb").write(b"{damaged")
r = reload(a); check("text:a" in r.blocks and "text:a2" not in r.blocks and getattr(r, "_restored_from_backup", False), "damaged primary, valid backup: the backup is used and reported")
os.remove(pa)
r = reload(a); check("text:a" in r.blocks, "missing primary, valid backup: the backup is used")
open(pa, "wb").write(b"{damaged"); open(pa + ".bak", "wb").write(b"{damaged")
r = reload(a); check(getattr(r, "_state_unreadable", False) and not r.blocks, "both damaged: a fresh start, with the damaged files kept aside")
check(os.path.exists(pa + ".unreadable"), "the damaged copy is kept for a look")
# a valid older file never replaces a valid newer one: a file with a later save number goes first
b = fresh("text:b"); pb = b.cfg["state_file"] + ".gz"
old = sg.read_state_file(pb + ".bak"); new = sg.read_state_file(pb)
os.utime(pb, (now - 500, now - 500)); os.utime(pb + ".bak", (now, now))     # dates say the backup is newer
check(sg.state_order(b.cfg["state_file"])[0] == pb and new["save_seq"] > old["save_seq"], "the save number beats misleading file dates")

# ---- a burst of changes ends with the latest state on the card ----
g6 = mk()
for i in range(30):
    block(g6, f"text:burst{i}"); g6._important = True; g6._last_save = 0; g6._save_state()
    if i % 7 == 0: g6._save_join()
g6._save_join(); g6._save_state(final=True)
st = read_state(g6.cfg["state_file"])
check(all(f"text:burst{i}" in st["blocks"] for i in range(30)), "after a burst the saved state is the latest in memory")
check(g6.saves_written < 31, "and not one write per change: %d" % g6.saves_written)

# ---- a failed final write leaves the last good copy ----
g7 = mk(); block(g7, "text:keep"); g7._save_state(force=True); block(g7, "text:lost")
real_replace = os.replace
def bad_replace(a, b):
    if str(a).endswith(".tmp"): raise OSError(5, "I/O error")
    return real_replace(a, b)
os.replace = bad_replace
try:
    g7._save_state(force=True, final=True)
finally:
    os.replace = real_replace
r = reload(g7)
check("text:keep" in r.blocks, "the last good copy survives a failed swap")
check(g7._save_failures >= 1, "and the failure is counted")

# ---- channel names are forgotten after 90 days, while running and after a restart ----
g8 = mk(); g8.chan_who = {"#zzalpha": {"Old Maker": [now - 200 * 86400, 5, now - 120 * 86400], "New Maker": [now - 5 * 86400, 9, now - 3600]},
                          "#zzgone": {"Older Maker": [now - 300 * 86400, 1, now - 300 * 86400]}}
gone = g8._chan_who_prune(now)
check(gone == 2 and set(g8.chan_who) == {"#zzalpha"} and list(g8.chan_who["#zzalpha"]) == ["New Maker"], "unheard names go, and a channel left empty goes: %s" % g8.chan_who)
g9 = mk(); g9.chan_who = {"#zzalpha": {"Old Maker": [now - 200 * 86400, 5, now - 100 * 86400], "New Maker": [now - 5 * 86400, 9, now - 3600]}}
g9._save_state(force=True)
st = read_state(g9.cfg["state_file"]); check(list(st["chan_who"]["#zzalpha"]) == ["New Maker"], "an old name is not saved")
raw = json.loads(gzip.decompress(open(g9.cfg["state_file"] + ".gz", "rb").read()))
raw["chan_who"]["#zzalpha"]["Stale Maker"] = [now - 300 * 86400, 2, now - 200 * 86400]
write_state(g9.cfg["state_file"], raw)
r = reload(g9); check("Stale Maker" not in r.chan_who.get("#zzalpha", {}) and "New Maker" in r.chan_who["#zzalpha"], "and one found in an old file is dropped on start")

# ---- the first rule write after a start is a baseline, not a change ----
g10 = mk(); g10.sync_log = [{"t": now, "rules": 100, "changed": 0, "first": True, "read_ms": 5, "write_ms": 20, "bytes": 4000}]
rep = g10._sync_report(now)
check(rep["changed_avg"] is None and rep["changed_last"] is None and rep["since_start_hours"] is not None, "the first write counts no changes: %s" % rep)
g10.sync_log.append({"t": now + 1, "rules": 101, "changed": 3, "first": False, "read_ms": 5, "write_ms": 30, "bytes": 4100})
rep = g10._sync_report(now + 2); check(rep["changed_avg"] == 3.0 and rep["changed_last"] == 3, "later writes count real changes: %s" % rep)
m = mock(); g11 = guard(m, floodguard=False); g11.sync_policy(force=True); g11.sync_policy(force=True)
rows = g11.sync_log
check(rows and rows[0]["first"] and rows[0]["changed"] == 0, "a real first write is marked first: %s" % rows[:1])

# ---- advice shows what it rests on ----
ui = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ui.html")).read()
check("Based on ${a.sample} names over ${a.hours} hours" in ui, "the page shows the sample size and hours beside the advice")
check("since the last restart" in ui and "changes are counted from the second write" in ui, "the page says rule-write figures are since the restart")

# ---- history that may be incomplete is said plainly ----
g13 = mk(); g13._restored_from_backup = True; g13._loaded_gap_h = 5.2
gaps = g13.history_gaps(time.time())
check(len(gaps) == 2 and any("last good copy" in x for x in gaps) and any("5 hours" in x for x in gaps), "gaps are listed: %s" % gaps)
g13b = mk(); check(g13b.history_gaps(time.time()) == [], "a normal start has none")
g13b.events_capped = time.time(); check(any("burst" in x for x in g13b.history_gaps(time.time())), "a capped burst is said")
check(g13b.health()["history_gaps"] and "records" in g13b.health(), "Health carries them")

# ---- a burst far beyond any real hour keeps memory bounded ----
g14 = mk(); g14.EVENTS_MAX = 50
m14 = mock(); g14 = guard(m14, floodguard=False); g14.EVENTS_MAX = 50
for i in range(120): m14.add("Burst Maker %d" % i, "hello there %d" % i, ["6E"], ago=30)
g14.poll_once(); g14.poll_once()
check(len(g14.events) <= 50, "recent messages are capped: %d" % len(g14.events))

# ---- the diagnostics file carries counts and timings, never names, keys, channels or text ----
m15 = mock(); g15 = guard(m15, floodguard=False)
g15.action("add_channel", {"name": "#zzsecretchan", "key": ""})
m15.add("Zed Quillfeather", "zzuniquetext hello", ["6E"], ago=30, key=sg.hashtag_secret("#zzsecretchan")); g15.poll_once(); g15.poll_once()
g15.chan_who = {"#zzsecretchan": {"Zed Quillfeather": [now, 1, now]}}
g15._save_error = "No space left on device"; g15._save_failures = 1
d15 = g15.diagnostics(); blob = json.dumps(d15)
for bad in ("Zed Quillfeather", "zzuniquetext", "#zzsecretchan", "zzsecretchan", sg.hashtag_secret("#zzsecretchan")):
    check(bad not in blob, "the export holds no %r" % bad[:12])
h15 = d15["health"]
check({"saves_deferred", "saves_stale", "records", "history_gaps", "save_parts"} <= set(h15) and h15["records"]["channel_names"] == 1, "it carries the new counts: %s" % sorted(h15))

# ---- the page ----
ui = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ui.html")).read()
check("<b>Side-effects:</b>" in ui and "m.risk.length>240" in ui, "a short side-effect note is shown, not folded")
check('<details class="ov-more"' not in ui and '<details class="map-about"' not in ui, "short notes are not behind a fold")
check("@media (min-width:561px)" in ui and "#plainSec{order:1}" in ui, "the four plain answers come first on wide screens too")
check('<span>Activity</span>' in ui and "<span>Logs</span>" not in ui, "the menu says Activity, like the page")
check('settings:["settings","display"]' in ui and 'settings:"General"' in ui and 'floodguard:["floodguard","fgsettings"]' in ui, "Settings holds General and Display, FloodGuard settings are a tab on the FloodGuard page")
check("h.history_gaps" in ui, "Health shows when history may be incomplete")
print(f"{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
