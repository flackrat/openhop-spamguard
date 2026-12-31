# 6.95.0: updating from the real 6.94.6, going back to it, switching the retired settings on there and updating again. Each step
# is a separate program with that version's own code, sharing one saved file and one openHop. Skipped where git doesn't have 6.94.6.
import io, json, os, subprocess, sys, tarfile, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); OLD = "267b25b8be9fc6f97c94bc8ce248bfc7765f9e07"
K7 = ("cross_channel_blocks", "repeat_discount", "idle_answer_holds", "advert_auto", "private_burst_hold", "packed_text_junk", "replay_watch")
if len(sys.argv) > 2:   # one step, run with the code in argv[1]
    sys.path.insert(0, sys.argv[1]); sys.path.insert(1, HERE); out, step = sys.argv[2:4]
    import spamguard  # noqa: F401  (before the test harness adds this version's folder)
    from harness import *
    import logging; logging.disable(logging.CRITICAL)
    m = mock(); f = os.path.join(out, "policy.json"); m.policy = json.load(open(f)) if os.path.exists(f) else m.policy
    def start():
        g = sg.SpamGuard({"openhop_url": f"http://127.0.0.1:{m.srv.server_address[1]}", "api_key": "t", "state_file": os.path.join(out, "state.json"), "hashtag_channels": ["#quarrytalk"]}); g.VERIFY_ADVERTS = False; return g
    def go(g): g.last_sync = 0; g.sync_pending = True; g.poll_once()
    g = start(); go(g)
    if step == "first":
        g.apply_settings({"mode": "protect"}); g._add_block("text:mine", "text", "made up words I blocked", "x", "manual", channel="Public", ttl=86400)
    if step in ("first", "on"):
        g.apply_settings({k: True for k in K7})
        g._add_block("ptype:4:7E", "ptype", {"ptype": 4, "hop": "7E"}, "60 flooded adverts", "type-auto", ttl=86400); g._add_block("ptype:5:5a:7E", "ptype", {"ptype": 5, "hop": "7E", "chan": 0x5A}, "40 messages", "chan-auto", ttl=86400)
        go(g); g._rw_save(); json.dump(g.export_backup(), open(os.path.join(out, "backup.json"), "w"), default=str)
    if step == "backup": g.import_backup(json.load(open(os.path.join(out, "backup.json")))); go(g)
    if step == "restart": g._save_state(force=True, final=True); g = start(); go(g)
    g._save_state(force=True, final=True); json.dump(m.policy, open(f, "w")); names = [r["name"] for r in m.policy["policy_engine"]["rules"]]
    print("STEP " + json.dumps({"version": sg.VERSION, "on": [k for k in K7 if g.cfg.get(k) or k in g.settings], "blocks": sorted(k for k in g.blocks if not k.startswith("junk")), "old": sum(":4:7E" in n or ":5a:" in n for n in names),
          "mine": any("text:mine" in n for n in names), "own rule": "my own rule" in names, "replays": os.path.exists(os.path.join(out, "state.json.replays")), "notes": sum("Retired" in a["msg"] for a in g.activity), "error": g.last_error}))
    sys.exit(0)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
p = subprocess.run(["git", "-C", ROOT, "archive", OLD, "spamguard.py", "campaign_ledger.py", "replay.py", "ui.html"], capture_output=True)
if p.returncode:
    print("skipped: git doesn't have 6.94.6 here\n0 passed, 0 failed"); sys.exit(0)
with tempfile.TemporaryDirectory() as tmp:
    old = os.path.join(tmp, "old"); tarfile.open(fileobj=io.BytesIO(p.stdout)).extractall(old, filter="data"); out = os.path.join(tmp, "state"); os.makedirs(out)
    def step(which, what):
        r = subprocess.run([sys.executable, os.path.abspath(__file__), old if which == "old" else ROOT, out, what], capture_output=True, text=True, timeout=300)
        line = next((l for l in r.stdout.splitlines() if l.startswith("STEP ")), None)
        if not line: print("FAIL", which, what, (r.stdout + r.stderr)[-800:]); sys.exit(1)
        return json.loads(line[5:])
    def clean(d, what):
        check(d["version"] == "6.95.0" or d["version"] > "6.95", f"{what}: the new version ran ({d['version']})")
        check(not d["on"] and d["blocks"] == ["text:mine"] and not d["old"] and not d["replays"], f"{what}: settings off, their holds gone here and in openHop, saved data gone ({d})")
        check(d["mine"] and d["own rule"] and not d["error"], f"{what}: the owner's own block and own openHop rule stay ({d})")
    a = step("old", "first"); check(a["version"] == "6.94.6" and len(a["on"]) == 7 and a["old"] == 2 and a["replays"], f"6.94.6 with all seven on and holding things ({a})")
    b = step("new", "load"); clean(b, "updated"); check(b["notes"] == 1, "one note says so")
    c = step("old", "load"); check(not c["on"] and c["mine"] and not c["old"], f"back on 6.94.6 they stay off by themselves ({c})")
    clean(step("new", "load"), "updated again")
    d = step("old", "on"); check(len(d["on"]) == 7 and d["old"] == 2, "back again, and all switched on by hand")
    e = step("new", "load"); clean(e, "updated a third time"); check(e["notes"] == 2, f"and it says so again, as it was switched on again ({e['notes']})")
    f = step("new", "restart"); clean(f, "after a restart"); check(f["notes"] == 2, "nothing more to say")
    clean(step("new", "backup"), "with a 6.94.6 backup put back")
    clean(step("new", "restart"), "and another restart")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
