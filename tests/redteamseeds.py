# Red-team seeds 11 and 23, kept as explicit regression cases (6.68.0).
# Seed 7 is the plain `redteam` entry in run_all.sh and must PASS. These two seeds are a KNOWN WEAKNESS: genuine
# newcomers are held by a shared-greeting text hold and by an automatic first-repeater block outside a lockdown,
# so the pass rule's "no newcomer stopped other than by design" line fails. The rule is not loosened to hide that.
# This test pins it in both directions:
#   - it fails if either seed fails in any OTHER way (spam stopped, regulars, net check-ins, alerts, rule ceiling), and
#   - it fails if a seed starts to PASS, so whoever fixes the weakness promotes the seed to a plain PASS check here.
import os, subprocess, sys
SEEDS = ("11", "23")
KNOWN = "no newcomer stopped other than by design"
fail = 0
for seed in SEEDS:
    env = dict(os.environ, SEED=seed)
    p = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "redteam.py")],
                       env=env, capture_output=True, text=True, timeout=800)
    out = (p.stdout + p.stderr).splitlines()
    checks = [l.strip() for l in out if l.strip().startswith(("ok ", "FAIL "))]
    bad = [l for l in checks if l.startswith("FAIL ") and not l.startswith("FAIL:")]
    verdict = [l for l in out if l.startswith(("PASS", "FAIL:"))]
    if not checks:
        print(f"FAIL seed {seed}: no checks printed (exit {p.returncode})"); fail += 1
    elif not bad and p.returncode == 0:
        print(f"FAIL seed {seed}: now PASSES, so the weakness is fixed: make it a plain PASS check"); fail += 1
    elif bad != [f"FAIL {KNOWN}"]:
        print(f"FAIL seed {seed}: failed in a new way: {bad}"); fail += 1
    else:
        print(f"seed {seed}: the one known weakness only ({verdict[-1][:90] if verdict else ''})")
print(f"{len(SEEDS) - fail} passed, {fail} failed")
sys.exit(1 if fail else 0)
