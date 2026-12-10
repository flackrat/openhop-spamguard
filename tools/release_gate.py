#!/usr/bin/env python3
"""Release gate: wait for the Tests workflow on the exact commit being released, and say whether to go on.

Fails closed: a run that failed, was cancelled, never appeared, could not be read, or did not finish in time all stop
the release. A re-run is the same run with a later attempt, so the newest result is the one that counts.

    python3 tools/release_gate.py OWNER/REPO COMMIT_SHA

Exit 0 only when the newest Tests run for that commit completed successfully.
"""
import subprocess
import sys
import time

MAX_POLLS = 150      # one a minute
MAX_READ_ERRORS = 5  # in a row
JQ = ('[.workflow_runs[]|select(.event=="push" or .event=="workflow_dispatch")]|.[0]'
      '|"\\(.status) \\(.conclusion)"')


def classify(reading: str) -> str:
    """'pass', 'fail' or 'wait' for a reading of the form 'STATUS CONCLUSION'."""
    r = (reading or "").strip()
    if r == "completed success":
        return "pass"
    if r.startswith("completed "):
        return "fail"   # failure, cancelled, skipped, timed_out, neutral, null: anything but success
    return "wait"       # queued, in_progress, waiting, no run yet ("null null")


def gate(read, sleep=time.sleep, say=print, max_polls: int = MAX_POLLS, max_errors: int = MAX_READ_ERRORS) -> int:
    errs = 0
    for i in range(1, max_polls + 1):
        try:
            r = read()
            errs = 0
        except Exception as e:   # any failure to read counts, whatever the kind
            errs += 1
            r = "none"
            say(f"Could not read the Tests runs ({errs}): {str(e)[:200]}")
            if errs >= max_errors:
                say("Cannot read the Tests result: not releasing")
                return 1
        verdict = classify(r)
        if verdict == "pass":
            say("Tests passed for this commit")
            return 0
        if verdict == "fail":
            say(f"Tests did not pass for this commit ({r}): not releasing")
            return 1
        say(f"Waiting for tests ({r}), {i} of {max_polls}")
        sleep(60)
    say("Tests did not finish in time: not releasing")
    return 1


def gh_reader(repo: str, sha: str):
    def read() -> str:
        p = subprocess.run(["gh", "api", f"repos/{repo}/actions/workflows/tests.yml/runs?head_sha={sha}&per_page=5", "--jq", JQ],
                           capture_output=True, text=True, timeout=120)
        if p.returncode != 0:
            raise RuntimeError(p.stderr.strip() or f"gh exited {p.returncode}")
        return p.stdout.strip()
    return read


def main(argv) -> int:
    if len(argv) != 3 or not argv[1] or not argv[2]:
        print("usage: release_gate.py OWNER/REPO COMMIT_SHA")
        return 1
    return gate(gh_reader(argv[1], argv[2]))


if __name__ == "__main__":
    sys.exit(main(sys.argv))
