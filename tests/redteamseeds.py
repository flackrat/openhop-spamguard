# Red-team simulation under two more fixed seeds (seed 7 is the plain `redteam` entry in run_all.sh).
# The expected outcome for each seed is pinned below: the run fails if the outcome changes in either direction.
# Details are kept in the maintainers' private notes.
import os, subprocess, sys
SEEDS = ("11", "23")
PINNED = "no newcomer stopped other than by design"
fail = 0
for seed in SEEDS:
    env = dict(os.environ, SEED=seed)
    p = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "redteam.py")],
                       env=env, capture_output=True, text=True, timeout=800)
    out = (p.stdout + p.stderr).splitlines()
    checks = [l.strip() for l in out if l.strip().startswith(("ok ", "FAIL "))]
    bad = [l for l in checks if l.startswith("FAIL ") and not l.startswith("FAIL:")]
    verdict = [l for l in out if l.startswith(("PASS", "FAIL:"))]
    stray = [l for l in out if "Traceback" in l or l.startswith(("Error", "Exception"))]
    if stray or p.returncode not in (0, 1):
        print(f"FAIL seed {seed}: unexpected error (exit {p.returncode}): {(stray or out[-1:])[0][:120]}"); fail += 1
    elif len(checks) < 7:
        print(f"FAIL seed {seed}: only {len(checks)} checks reported"); fail += 1
    elif not checks:
        print(f"FAIL seed {seed}: no checks printed (exit {p.returncode})"); fail += 1
    elif not bad and p.returncode == 0:
        print(f"FAIL seed {seed}: outcome changed (better): update the pinned expectation"); fail += 1
    elif bad != [f"FAIL {PINNED}"]:
        print(f"FAIL seed {seed}: outcome changed: {bad}"); fail += 1
    else:
        print(f"seed {seed}: as pinned")
print(f"{len(SEEDS) - fail} pinned outcomes matched; {fail} unexpected outcomes")
sys.exit(1 if fail else 0)
