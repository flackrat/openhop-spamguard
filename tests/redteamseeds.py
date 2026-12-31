# Red-team simulation under two more fixed seeds (seed 7 is the plain `redteam` entry in run_all.sh).
# The expected outcome for each seed is pinned below: the run fails if the outcome changes in either direction.
# Details are kept in the maintainers' private notes.
import os, subprocess, sys
from redteam_seedjudge import judge, PINNED
SEEDS = ("11", "23")
# 6.72.0: a flood of new names is now held by design, so both seeds pass; the newcomers it held are counted and shown
# separately by redteam.py ("N by design"), not hidden.
# 6.95.0: the simulation's clock is fixed now, so a seed no longer varies with the time of day it runs.
PIN = {"11": None, "23": None}
fail = 0
for seed in SEEDS:
    env = dict(os.environ, SEED=seed)
    p = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "redteam.py")],
                       env=env, capture_output=True, text=True, timeout=800)
    out = (p.stdout + p.stderr).splitlines()
    good, msg = judge(seed, out, p.returncode, PIN.get(seed, PINNED))
    print(msg)
    if not good:
        fail += 1
print(f"{len(SEEDS) - fail} pinned outcomes matched; {fail} unexpected outcomes")
sys.exit(1 if fail else 0)
