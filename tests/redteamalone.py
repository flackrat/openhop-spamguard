# The red team one attack at a time, so none is stopped only because another was running (6.95.0), and once with
# everything together on the settings SpamGuard ships with. The floors are loose on purpose: they catch a check that
# stops working, not a change of a few messages. Prints one line for each.
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
def run(**env):
    p = subprocess.run([sys.executable, os.path.join(HERE, "redteam.py")], env=dict(os.environ, SEED="7", **env), capture_output=True, text=True, timeout=850)
    return p.returncode, p.stdout + p.stderr
FLOOR, EXPERIMENTAL = 80, 40
rc, out = run(ALONE="1")
rows = {d["name"].split()[0]: d for d in (json.loads(l[5:]) for l in out.splitlines() if l.startswith("SOLO "))}
check(rc == 0 and len(rows) == 25, f"every attack ran ({len(rows)} of 25, exit {rc})\n{out[-1500:] if rc else ''}")
for n, d in sorted(rows.items(), key=lambda x: int(x[0])):
    if d.get("error"): check(False, f"{d['name']}: {d['error']}"); continue
    p = d["people"]; held = lambda k: 100 * (p.get(k) or [0, 0])[1] / max(1, (p.get(k) or [0, 0])[0])
    if n in ("24", "25"):   # nobody here is spam
        print(f"  {d['name']}: known people held {held('genuine-crowd, known'):.0f}%, newcomers {held('genuine-crowd, new'):.0f}%")
        check(held("genuine-crowd, known") <= 25 and (n == "24" or held("genuine-crowd, new") <= 25), f"{d['name']}: people held {p}")
        continue
    rate = 100 * d["stopped"] / max(1, d["sent"])
    print(f"  {d['name']}: {d['stopped']} of {d['sent']} stopped, regulars held {held('genuine-regular'):.0f}%")
    check(d["sent"] >= 10 and rate >= (EXPERIMENTAL if n in ("18", "19") else FLOOR), f"{d['name']}: only {d['stopped']} of {d['sent']} stopped")
    check(held("genuine-regular") <= 15, f"{d['name']}: regulars held {p.get('genuine-regular')} {d['why']}")
rc, out = run(SHIPPED="1")
last = [l for l in out.splitlines() if l.startswith(("PASS", "FAIL"))]
print("  settings as shipped:", last[-1] if last else out[-300:]); check(rc == 0, "everything together on the settings SpamGuard ships with")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
