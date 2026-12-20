# 6.87.0: experimental ideas that were retired. A saved "on" from an older install is dropped, behaviour stays off,
# a one-time note says so, and a setting that was not retired is left alone. Made-up values only.
import logging, json, os, gzip
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
RET = ("machine_block", "spoof_check")
m = mock(); g = guard(m, floodguard=False); g.apply_settings({"mode": "protect", "cross_channel_blocks": True})
g._save_state(force=True)
st = g.file_cfg["state_file"]
path = next(p for p in (st, st + ".gz") if os.path.exists(p))
opener = gzip.open if path.endswith(".gz") else open
with opener(path, "rt") as f: data = json.load(f)
data.setdefault("settings", {}).update({"machine_block": "all", "spoof_check": True})
with opener(path, "wt") as f: json.dump(data, f)
g2 = sg.SpamGuard(dict(g.file_cfg))
check(all(k not in g2.settings and k not in g2.cfg for k in RET), "R1 a saved 'on' for a retired setting is dropped on load")
check(all(k not in sg.META_BY_KEY and k not in sg.DEFAULT_CONFIG for k in RET), "R2 the settings no longer exist on the Settings page")
check(g2.cfg.get("cross_channel_blocks") is True, "R3 a setting that was not retired keeps its value")
notes = [a for a in g2.activity if "Retired and switched off" in str(a)]
check(len(notes) == 1 and "Stop machine messages" in str(notes[0]) and "Show how real a route looks" in str(notes[0]), "R4 one note names what was switched off")
g2._save_state(force=True)
g3 = sg.SpamGuard(dict(g.file_cfg))
check(not any("Retired and switched off" in str(a) for a in g3.activity if a not in notes), "R5 the note is not repeated on the next start")
check(g3.apply_settings({"machine_block": "all", "spoof_check": True}) is not None and all(k not in g3.cfg for k in RET), "R6 an old page or script asking for one is ignored")
check(g2.status()["summary"]["machine_stop"] is False and not any("machine" in r.get("name", "") for r in g2.build_rule_sets()[0]), "R7 no machine rule is ever built")
# the cleaned state is written back, not only fixed in memory
g2._save_state(force=True)
with opener(path, "rt") as f: after = json.load(f)
check(not any(k in (after.get("settings") or {}) for k in RET), "R8 the next save leaves no retired value in the saved file")
# the config file route, separate from saved state
m4 = mock(); g4 = guard(m4, floodguard=False, machine_block="all", spoof_check=True)
check(all(k not in g4.cfg for k in RET) and g4.cfg.get("cross_channel_blocks") is False, "R9 retired keys in the config file are ignored and others untouched")
check(not any("machine" in r.get("name", "") for r in g4.build_rule_sets()[0]), "R10 config-file 'on' builds no machine rule")
check(any("Retired and switched off" in str(a) for a in g4.activity), "R11 the note also shows when it was only the config file")
print("testretired687: %d ok, %d failed" % (ok, fail)); sys.exit(1 if fail else 0)
