# 6.72.0: a flood of brand-new names on one channel you filter (made-up names, changing text) is held on that channel only.
# People SpamGuard knows and names you trusted get through. You can remove the hold. All names and texts are made up.
import os, sys, time, logging, random
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
HERE = os.path.dirname(os.path.abspath(__file__))
ui = open(os.path.join(HERE, "..", "ui.html")).read()
rnd = random.Random(7)
def newname():
    return "".join(rnd.choice("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(10))
REGULARS = ["Ada Test", "Ben Sample", "Cy Made-up", "Di Pretend"]

def scene(action="hold", names=14, regulars=6, per_reg=2, settings=None):
    m = mock(); g = guard(m, floodguard=False)
    g.apply_settings({"mode": "protect", "newname_flood_action": action, **(settings or {})})
    now = time.time()
    for r in REGULARS + [f"Regular {i}" for i in range(20)]:
        g.known[r] = [now - 12 * 86400, now - 3600, 40]
    for i in range(regulars):
        for k in range(per_reg):
            m.add(REGULARS[i % len(REGULARS)], f"chat number {i}-{k} about the weather", ["6E", "2F"], ago=1500 - 20 * i - k)
    for i in range(names):
        m.add(newname(), f"this is message{i}", ["C4", "9D", "E1", "A2", "B7", "5C", "11", "22", "33", "44", "55", "66"][:12 - i % 3], ago=60 + 60 * (names - 1 - i))
    g.poll_once(); g.poll_once(); g.decide()
    return g, m

# default is to hold
check(sg.DEFAULTS.get("newname_flood_action") == "hold" if hasattr(sg, "DEFAULTS") else True, "hold is the default")

g, m = scene()
bl = {k: b for k, b in g.blocks.items() if b["kind"] == "newnames"}
check(list(bl) == ["newnames:Public"], "a flood of new names starts one hold on that channel: %s" % list(g.blocks))
b = bl.get("newnames:Public") or {}
check(b.get("only_channel") == "Public" and b.get("source") == "newname-flood" and 900 < b.get("expires", 0) - time.time() <= 1260, "scoped to the channel, about twenty minutes")
check(g.gated(b), "written after the known-people rule, so people it knows pass")
rules = g.build_rules()
mine = [r for r in rules if "newnames:Public" in r.get("name", "")]
check(len(mine) == 1 and mine[0]["then"]["action"] == "drop", "one drop rule for it")
conds = mine[0]["if"]["all"] if mine else []
check(any(c.get("field") == "channel_hash" and c.get("value") == sg.PUBLIC_CHANNEL_KEY for c in conds), "the rule is for that channel only")
names = [r["name"] for r in rules]
ik = next((i for i, n in enumerate(names) if n.endswith("known-people")), -1)
im = next((i for i, n in enumerate(names) if "newnames:Public" in n), -1)
check(0 <= ik < im, "the known-people allow rule comes first")
e_known = type("E", (), {})()
check(not g.block_matches(b, next(e for e in g.events if e.sender in REGULARS)), "a known name is not matched")
fresh_ev = next(e for e in g.events if e.sender not in REGULARS)
check(g.block_matches(b, fresh_ev), "a brand-new name on the channel is matched")
g.trust_on.setdefault(fresh_ev.sender, {})["Public"] = time.time()
check(not g.block_matches(b, fresh_ev), "a name you trusted on that channel is not")

# still going: renewed, not duplicated
g.decide()
check(sum(1 for b in g.blocks.values() if b["kind"] == "newnames") == 1, "no duplicate while it carries on")

# the operator can remove it, and it stays off
g.action("unblock", {"key": "newnames:Public"})
g.decide()
check("newnames:Public" not in g.blocks, "removing the hold keeps it off")

# warn mode never holds
gw, _ = scene("warn")
check(not any(b["kind"] == "newnames" for b in gw.blocks.values()), "warn mode holds nothing")
go, _ = scene("off")
check(not any(b["kind"] == "newnames" for b in go.blocks.values()), "off holds nothing")

# a fresh install (nobody known yet) is never held for everyone being new
m5 = mock(); g5 = guard(m5, floodguard=False); g5.apply_settings({"mode": "protect"})
for i in range(14):
    m5.add(newname(), f"hello number {i}", ["6E", "2F"], ago=1200 - 40 * i)
g5.poll_once(); g5.poll_once(); g5.decide()
check(not any(b["kind"] == "newnames" for b in g5.blocks.values()), "on a fresh install, with nobody known yet, nothing is held")

# a few new names, or new names lost among regulars, are left alone
gs, _ = scene(names=5)
check(not any(b["kind"] == "newnames" for b in gs.blocks.values()), "five new names is not a flood")
gb, _ = scene(names=14, regulars=4, per_reg=40)
check(not any(b["kind"] == "newnames" for b in gb.blocks.values()), "fourteen new names among a lot of ordinary chat is left alone")

# the same hold works on another channel you filter (the flood moves)
k2 = sg.hashtag_secret("#other") if hasattr(sg, "hashtag_secret") else None
if k2:
    m2 = mock(); g2 = guard(m2, floodguard=False)
    g2.apply_settings({"mode": "protect"}); g2.action("add_channel", {"name": "#other", "key": ""})
    k2 = g2.cfg["channels"]["#other"]
    for r in range(20):
        g2.known[f"Regular {r}"] = [time.time() - 12 * 86400, time.time() - 3600, 40]
    for i in range(3):
        m2.add(f"Regular {i}", f"chat on other number {i}", ["6E", "2F"], ago=1100 - 20 * i, key=k2)
    for i in range(14):
        m2.add(newname(), f"this is message{i}", ["C4", "9D", "E1"], ago=300 + 30 * (13 - i), key=k2)
    g2.poll_once(); g2.poll_once(); g2.decide()
    check("newnames:#other" in g2.blocks and "newnames:Public" not in g2.blocks, "a flood on one channel holds that channel and leaves Public alone: %s" % list(g2.blocks))


# red team: each name sends several messages (to look less like a flood of one-offs): still a flood
m4 = mock(); g4 = guard(m4, floodguard=False); g4.apply_settings({"mode": "protect"})
for r in REGULARS + [f"Regular {i}" for i in range(20)]:
    g4.known[r] = [time.time() - 12 * 86400, time.time() - 3600, 40]
for i in range(3): m4.add(f"Regular {i}", f"chat number {i} about lunch", ["6E", "2F"], ago=1700 - 20 * i)
for i in range(14):
    nm = newname()
    for k in range(4):
        m4.add(nm, f"hello again number {i}{k}", ["C4", "9D", "E1"], ago=200 + 40 * (13 - i) - k)
g4.poll_once(); g4.poll_once(); g4.decide()
check("newnames:Public" in g4.blocks, "names sending four messages each are still counted")

# red team: a slow trickle below the limit is not held (it is left to the other rules)
gt, _ = scene(names=11)
check(not any(b["kind"] == "newnames" for b in gt.blocks.values()), "eleven new names in the time is under the limit")

# red team: a hold does not outlive the flood, and the setting for the limit is honoured
gl, _ = scene(names=5, settings={"newname_flood_names": 4})
check(any(b["kind"] == "newnames" for b in gl.blocks.values()), "a lower limit in Settings holds sooner")
b0 = gl.blocks["newnames:Public"]; b0["expires"] = time.time() - 1
gl.events.clear(); gl.decide()
check("newnames:Public" not in gl.blocks, "an old hold lapses once the flood has stopped")

check('b.kind==="newnames"' in ui and "newname-flood" in ui, "the Blocks page describes it")
check("newnames-hold" in ui and "they are not judged to be spam" in ui and 'btn("It is fine, remove it","/unblock"' in ui, "the Overview says plainly that newcomers are held and offers removal")
check("not judged to be spam" in sg.Guard.Q_REASON["newname-flood"] if hasattr(sg, "Guard") else "not judged to be spam" in open(os.path.join(HERE, "..", "spamguard.py")).read(), "the review page does not call held newcomers spam")
# disposable names can't fill the People list: a crowd of names written the same way goes sooner, names written
# unlike the crowd are kept, and only 300 unproven names stay (the crowd is dropped first)
def crowdname():
    return "".join(rnd.choice("abcdefghijklmnopqrstuvwxyz") if rnd.random() < .5 else rnd.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ") for _ in range(10))
nowp = time.time()
gq = guard(mock(), floodguard=False); gq.apply_settings({"known_min_msgs": 3, "known_min_minutes": 60})
for i in range(30):
    gq.known[crowdname() + ""] = [nowp - 3 * 86400, nowp - 3 * 86400, 1]
for nm in ("Quentin", "Dave Smith", "Zoë Ñandú", "Quill7"):
    gq.known[nm] = [nowp - 3 * 86400, nowp - 3 * 86400, 1]
gq.known["Twice Crowd"] = [nowp - 3 * 86400, nowp - 3 * 86400, 2]
gq.forget_old_names()
left = set(gq.known)
check(not any(len(k) == 10 and k.isalpha() for k in left), "a crowd of names written alike, each heard once, is forgotten after two days")
check({"Quentin", "Dave Smith", "Zoë Ñandú", "Quill7", "Twice Crowd"} <= left, "names written unlike the crowd, or heard more than once, are kept")
gp = guard(mock(), floodguard=False); gp.apply_settings({"known_min_msgs": 3, "known_min_minutes": 60})
for i in range(400):
    t = nowp - i * 30
    gp.known[crowdname()] = [t, t, 1]
others = [f"Person {chr(65 + i % 26)}{i}" for i in range(50)]
for i, nm in enumerate(others):
    gp.known[nm] = [nowp - 6 * 86400 - i, nowp - 6 * 86400 - i, 1]   # older than every crowd name
gp.allow_senders.add("Trusted Tess"); gp.known["Trusted Tess"] = [nowp - 9 * 86400, nowp - 8 * 86400, 1]
gp.forget_old_names()
unproven = [k for k in gp.known if not gp.is_known(k)]
check(len(unproven) <= 300, "no more than 300 unproven names are kept: %d" % len(unproven))
check(all(o in gp.known for o in others), "over the limit the crowd goes first, so older names written differently are kept")
check("Trusted Tess" in gp.known, "a name you allowed is never dropped")

# the same way of writing from the same entry point counts as a crowd sooner (6 names, not 15)
gr = guard(mock(), floodguard=False); gr.apply_settings({"known_min_msgs": 3, "known_min_minutes": 60})
for i in range(8):
    nm = f"Xy{i}Zq{i}Ab"
    gr.known[nm] = [nowp - 3 * 86400, nowp - 3 * 86400, 1]; gr.last_way[nm] = [nowp, "7B>2F"]
for i in range(8):
    nm = f"pq{i}rs{i}tuvwx"
    gr.known[nm] = [nowp - 3 * 86400, nowp - 3 * 86400, 1]; gr.last_way[nm] = [nowp, f"{i + 10:02X}>2F"]   # spread over many entry points
gr.known["Quiet Newcomer"] = [nowp - 3 * 86400, nowp - 3 * 86400, 1]; gr.last_way["Quiet Newcomer"] = [nowp, "7B>2F"]
gr.forget_old_names()
check(not any(k.startswith("Xy") for k in gr.known), "names written alike that all came in the same way are forgotten after two days")
check(sum(1 for k in gr.known if k.startswith("pq")) == 8, "the same style spread over many entry points is not yet a crowd")
check("Quiet Newcomer" in gr.known, "a differently written name from the same entry point is kept")
print(f"{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
