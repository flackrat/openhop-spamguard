# 6.95.0: seven more experimental settings are retired and two became standard. An install that had them all on, and holding
# things, ends up as if it never had: at the first check, across restarts, and when an old profile, backup or page brings
# them back. Made-up values only.
import gzip, logging
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
GONE = ("cross_channel_blocks", "repeat_discount", "idle_answer_holds", "advert_auto", "private_burst_hold", "packed_text_junk", "replay_watch")
NOW = ("copy_far_only", "route_narrowing")
check(set(GONE) <= set(sg.RETIRED_EXPERIMENTAL) and set(NOW) == set(sg.STANDARD_NOW) and all(k not in sg.META_BY_KEY and k not in sg.DEFAULT_CONFIG for k in GONE + NOW), "none of them is a setting any more")
check(sg.META_BY_KEY["source_holds"]["group"] == "FloodGuard" and sg.DEFAULT_CONFIG["source_holds"] == "off", "congestion holds are an ordinary FloodGuard setting, still off until chosen")
def read(p):
    p = next(x for x in (p, p + ".gz") if os.path.exists(x))
    with (gzip.open if p.endswith(".gz") else open)(p, "rt") as f: return p, json.load(f)
m = mock(); g = guard(m, symbol_junk=True, hashtag_channels=["#quarrytalk"]); g.apply_settings({"mode": "protect", "source_holds": "watch"})
def go(g): g.last_sync = 0; g.sync_pending = True; g.poll_once()
g._add_block("ptype:4:7E", "ptype", {"ptype": 4, "hop": "7E"}, "60 flooded adverts", "type-auto", ttl=86400)
g._add_block("ptype:0:7E", "ptype", {"ptype": 0, "hop": "7E"}, "60 flooded requests", "type-auto", ttl=86400)
g._add_block("ptype:5:5a:7E", "ptype", {"ptype": 5, "hop": "7E", "chan": 0x5A}, "40 messages", "chan-auto", ttl=86400)
g._add_block("text:mine", "text", "made up words I blocked", "x", "manual", channel="Public", ttl=86400)
for b in g.blocks.values(): b.pop("by", None)   # as an earlier version saved them
g.settings["type_auto"] = True; g._save_state(force=True, final=True); path, st = read(g.file_cfg["state_file"])
st["settings"].update({k: True for k in GONE + NOW}); st["hist_last"] = dict(st.get("hist_last") or {}, **{k: True for k in GONE + NOW})
st["activity"] = [{"ts": time.time() - 60 - i, "msg": f"line {i}"} for i in range(300)];   # a busy repeater: the list is full
assert "hist_last" in st; st.update(rw_flags=[{"ts": time.time(), "kind": "packet"}], rw_adv={"AA": 1})
with (gzip.open if path.endswith(".gz") else open)(path, "wt") as f: json.dump(st, f)
extra = g.file_cfg["state_file"] + ".replays"
with open(extra, "wb") as f: f.write(b"x" * 100)
def clean(g, when):
    go(g); names = [r["name"] for r in m.policy["policy_engine"]["rules"]]
    check(not any(k in g.settings or k in g.cfg for k in GONE + NOW), f"{when}: none of them is on")
    check(not any(":4:7E" in n or ":5a:" in n for n in names) and not {"ptype:4:7E", "ptype:5:5a:7E"} & set(g.blocks), f"{when}: what they held is let go, in openHop too")
    check("text:mine" in g.blocks and "ptype:0:7E" in g.blocks, f"{when}: your own blocks and other settings' holds stay")
    check(sum("Retired and switched off" in str(a) for a in g.activity) == 1, f"{when}: said once")
g2 = sg.SpamGuard(dict(g.file_cfg)); clean(g2, "after the update")
check(g2.cfg["source_holds"] == "watch", "a setting that only moved keeps what you chose")
said = {h["key"]: (h["label"], h["new"]) for h in g2.settings_history}; check(all(said.get(k) == (sg.RETIRED_EXPERIMENTAL[k], "retired") for k in GONE) and all(said.get(k) == (sg.STANDARD_NOW[k], "always on, no longer a setting") for k in NOW), f"the list of changes says so in plain words ({said})")
check(not os.path.exists(extra), "the file one of them kept is gone")
g2._save_state(force=True, final=True); _, st = read(g.file_cfg["state_file"])
check(not any(k in st["settings"] for k in GONE + NOW) and "rw_flags" not in st and "rw_adv" not in st, "nothing of them is left in the saved file")
for i in (1, 2):
    g2 = sg.SpamGuard(dict(g.file_cfg)); clean(g2, f"restart {i}"); g2._save_state(force=True, final=True)
g2.apply_settings({k: True for k in GONE + NOW}); clean(g2, "an old page asking for them")
p = g2.current_profile(); p["values"] = dict(p.get("values") or {}, **{k: True for k in GONE + NOW})
p["values"]["newname_flood_names"] = 14; g2.apply_profile(p)
check(g2.cfg["newname_flood_names"] == 14, "a profile saved before still loads, without them")
g2.settings["type_auto"] = True; g2.rebuild_cfg(); clean(g2, "an old profile")
g2.profiles["Home"] = dict(p, values=dict(p["values"])); g2.profile_in_use = "Home"; g2.apply_profile(p); g2._save_state(force=True, final=True); g4 = sg.SpamGuard(dict(g.file_cfg))
check(not set(g4.profiles["Home"]["values"]) & set(GONE + NOW) and not g4.profile_modified(), "a saved profile is cleaned too, and isn't shown as changed because of them")
# a config file that names one: said once, and it goes no further
cfgp = os.path.join(TMP, "old.json")
with open(cfgp, "w") as f: json.dump({"replay_watch": True, "copy_far_only": True}, f)
fc = sg.load_config(cfgp); g3 = guard(mock(), **{k: v for k, v in fc.items() if k in GONE + NOW})
check("copy_far_only" not in fc and "replay_watch" not in g3.cfg and any("Watch for old packets" in str(a) for a in g3.activity), "a config file that still names one is told about it, and it stays off")
print("testretired695: %d ok, %d failed" % (ok, fail)); sys.exit(1 if fail else 0)
