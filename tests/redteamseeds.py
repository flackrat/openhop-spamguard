# 6.66.0: the red-team simulation under two more fixed seeds, so one lucky seed can't be the whole assurance.
# (Seed 7 is the plain `redteam` entry in run_all.sh.) Each run must end PASS under the same pass rule.
# NOT IN run_all.sh YET: on 8 December 2026 both seeds FAIL the pass rule, because genuine newcomers are held by a
# shared-greeting text hold and by an automatic first-repeater block outside a lockdown. The rule is not loosened to
# hide that. Add this to the suite once the owner decides how to treat those holds.
import os, subprocess, sys
SEEDS = ("11", "23")
fail = 0
for seed in SEEDS:
    env = dict(os.environ, SEED=seed)
    p = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "redteam.py")],
                       env=env, capture_output=True, text=True, timeout=800)
    lines = [l for l in (p.stdout + p.stderr).splitlines() if l.startswith(("PASS", "FAIL"))]
    print(f"seed {seed}: " + (lines[-1] if lines else f"no verdict (exit {p.returncode})"))
    if p.returncode != 0 or not lines or not lines[-1].startswith("PASS"):
        fail += 1
        print("FAIL seed", seed); print("\n".join((p.stdout + p.stderr).splitlines()[-8:]))
print(f"{len(SEEDS) - fail} passed, {fail} failed")
sys.exit(1 if fail else 0)
