# 6.82.0: under sustained abuse, everything that grows with held or marked messages stays bounded:
# the held list, per-name offence counts, answers kept for Undo, spam-marked names, trust entries, rules. Made-up names.
import time, logging, random
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
rnd = random.Random(11)
def nn(n=9): return "".join(rnd.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(n))
m = mock(); g = guard(m, floodguard=False); g.apply_settings({"mode": "protect"})
OPERATOR = [f"Q{i}Operator Pick" for i in range(40)]   # decisions the owner made before the attack
for n in OPERATOR[:20]: g.allow_senders.add(n)
for n in OPERATOR[20:]: g.trust_on[n] = {"Public": time.time()}
for r in range(8):
    for i in range(1500):
        m.add(nn(), f"made-up shop {i % 30} cheap upgrades {r}", ["%02X" % rnd.randrange(256), "%02X" % rnd.randrange(256), "9D"], ago=2400 - r * 280 + i * 0.1)
    g.poll_once(); g.decide()
q = g.quarantine({"status": "all"})
check(len(q["rows"]) <= 5000, f"held list bounded ({len(q['rows'])})")
for k in ("offences", "spam_marked", "verdict_done", "trust_on", "on_watch"):
    v = getattr(g, k, None)
    if v is not None: check(len(v) <= 20000, f"{k} bounded ({len(v)})")
# an owner answering thousands of held messages keeps Undo memory and trust entries bounded too
rows = q["rows"][:600]
for i, r in enumerate(rows):
    g.give_verdict({"verdict": "not_spam" if i % 2 else "spam", "sender": r["sender"], "text": r["text"], "path": r.get("path") or ["07"],
                    "packet": r.get("packet") or "p%d" % i, "channel": r.get("channel") or "Public", "status": r.get("status") or "held", "confirm": True})
check(len(g.verdict_done) <= 5000, f"Undo memory bounded ({len(g.verdict_done)})")
check(len(g.blocks) <= 1100, f"holds bounded ({len(g.blocks)})")
rules = g.build_rule_sets(); check(len(rules[0]) + len(rules[1]) <= g.rule_ceiling(), "rules stay under the ceiling")
# the saved copy stays small, loads back quickly, and the owner's decisions survive the churn and the reload
import os, json
g._save_join(); g._save_state(force=True); g._save_join()
sp = g.cfg["state_file"]; size = sum(os.path.getsize(x) for x in (sp, sp + ".gz") if os.path.exists(x))
check(size < 20_000_000, f"saved state stays small ({size / 1e6:.1f} MB)")
t0 = time.time(); g2 = sg.SpamGuard(dict(g.file_cfg)); took = time.time() - t0
check(took < 30, f"reload is quick ({took:.1f} s)")
check(all(n in g2.allow_senders for n in OPERATOR[:20]) and all(g2.trusted_here(n, "Public") for n in OPERATOR[20:]), "the owner's trust decisions are all still there after the attack and a reload")
check(len(g2.blocks) <= 1100 and len(g2.verdict_done) <= 5000, "bounded after reload too")
print(f"testholdcap682: {ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
