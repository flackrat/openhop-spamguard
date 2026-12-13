# How the seeds runner (redteamseeds.py) judges one red-team run, kept apart so it can be tested on its own
# (testseedjudge670.py) with broken output: each way a run can be wrong must be reported as a failure.
PINNED = "no newcomer stopped other than by design"

def judge(seed, out, rc, pinned=PINNED):
    """(ok, message) for one run's output lines and exit code."""
    checks = [l.strip() for l in out if l.strip().startswith(("ok ", "FAIL "))]
    bad = [l for l in checks if l.startswith("FAIL ") and not l.startswith("FAIL:")]
    stray = [l for l in out if "Traceback" in l or l.startswith(("Error", "Exception"))]
    if stray or rc not in (0, 1):
        return False, f"FAIL seed {seed}: unexpected error (exit {rc}): {(stray or out[-1:] or ['no output'])[0][:120]}"
    if len(checks) < 7:
        return False, f"FAIL seed {seed}: only {len(checks)} checks reported"
    if pinned is None:   # pinned as a clean pass
        if not bad and rc == 0:
            return True, f"seed {seed}: as pinned (clean pass)"
        return False, f"FAIL seed {seed}: outcome changed (worse): {bad or out[-1:]}"
    if not bad and rc == 0:
        return False, f"FAIL seed {seed}: outcome changed (better): update the pinned expectation"
    if bad != [f"FAIL {pinned}"]:
        return False, f"FAIL seed {seed}: outcome changed: {bad}"
    return True, f"seed {seed}: as pinned"
