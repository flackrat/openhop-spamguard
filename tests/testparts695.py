# 6.95.0: GitHub runs the tests in shares, side by side. Every test must be in exactly one share, and the one result that
# merges and releases wait for ("tests") must fail unless every share and check passed.
import os, re, subprocess, sys
import yaml
HERE = os.path.dirname(os.path.abspath(__file__)); ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
def names(part=""):
    p = subprocess.run(["bash", os.path.join(HERE, "run_all.sh"), "--list"], env=dict(os.environ, SG_PART=part), capture_output=True, text=True, timeout=300)
    return p.returncode, [l for l in p.stdout.splitlines() if re.fullmatch(r"\w+", l)]
_, every = names()
check(len(every) > 200 and len(every) == len(set(every)), f"every test is listed once ({len(every)}, {len(set(every))})")
for t in every: check(os.path.exists(os.path.join(HERE, t + ".py")), f"{t}.py exists")
for of in (1, 2, 6, 7):
    parts = [names(f"{i}/{of}")[1] for i in range(1, of + 1)]
    check(sorted(sum(parts, [])) == sorted(every), f"{of} shares: every test in exactly one")
    check(max(map(len, parts)) - min(map(len, parts)) <= 1, f"{of} shares of the same size {[len(p) for p in parts]}")
for bad in ("0/6", "7/6", "x", "3/", "/6", "1/0"): check(names(bad)[0] == 2, f"a share that makes no sense is refused ({bad})")
wf = yaml.safe_load(open(os.path.join(HERE, "..", ".github", "workflows", "tests.yml"))); jobs = wf["jobs"]; part = jobs["suite"]["strategy"]["matrix"]["part"]
step = next(s for s in jobs["suite"]["steps"] if "SG_PART" in (s.get("env") or {}))
check(part == list(range(1, len(part) + 1)) and step["env"]["SG_PART"].endswith(f"/{len(part)}"), f"the workflow runs every share ({part}, {step['env']['SG_PART']})")
check(jobs["suite"]["strategy"].get("fail-fast") is False, "one failing share doesn't hide another's result")
# the step itself, with a sudo that passes nothing on (as on GitHub's machines) and a stand-in for the tests
import tempfile
def share(stand_in):
    d = tempfile.mkdtemp(); os.makedirs(d + "/bin"); os.makedirs(d + "/tests")
    open(d + "/bin/sudo", "w").write('#!/bin/bash\n[ "$1" = -E ] && shift\n[ "$1" = env ] || exit 0\nshift; exec env -i "$@"\n'); os.chmod(d + "/bin/sudo", 0o700)
    open(d + "/tests/run_all.sh", "w").write(stand_in)
    return subprocess.run(["bash", "-e", "-c", step["run"]], cwd=d, env=dict(os.environ, PATH=d + "/bin:" + os.environ["PATH"], PART="2", SG_PART="2/6"),
                          capture_output=True, text=True, timeout=60)
r = share('echo "Share ${SG_PART%/*} of ${SG_PART#*/}: 55 tests"; echo "$SG_TEST_PY" | grep -q coverage'); check(r.returncode == 0 and "Share 2 of 6" in r.stdout, f"each machine gets its own share ({r.returncode}, {r.stdout[:80]})")
check(share('echo "ok all of them"').returncode != 0, "running something other than its share counts as failing")
check(share('echo "Share 2 of 6: 55 tests"; exit 1').returncode != 0, "a failing share fails")
last = jobs["tests"]
check(set(last["needs"]) == {"checks", "suite"} and last["if"] == "always()", "the final result waits for all of it and always reports, as a skipped job would count as a pass")
gate = last["steps"][0]
for c, s, want in (("success", "success", 0), ("failure", "success", 1), ("success", "failure", 1), ("success", "cancelled", 1), ("skipped", "success", 1), ("success", "skipped", 1), ("", "", 1)):
    check((subprocess.run(["bash", "-e", "-c", gate["run"]], env=dict(os.environ, CHECKS=c, SUITE=s), capture_output=True).returncode != 0) == bool(want), f"checks {c or 'none'}, tests {s or 'none'}")
check(gate["env"] == {"CHECKS": "${{ needs.checks.result }}", "SUITE": "${{ needs.suite.result }}"}, "and reads the real results")
check(not any(s.get("continue-on-error") for j in ("checks", "suite", "tests") for s in jobs[j]["steps"]), "nothing is allowed to fail quietly")
check(all(0 < jobs[j].get("timeout-minutes", 0) <= 90 for j in ("checks", "suite", "tests")), "a share that hangs is stopped, which counts as failing, well before a release gives up waiting")
for t in ("testretired695", "testcycle695", "testmigrate", "testa11y", "testpages695"): check(t in every, f"part of what the result covers: {t}")
text = " ".join(str(s.get("name")) for s in jobs["checks"]["steps"])
for w in ("Dependency review", "Privacy check", "Leak check", "Coding standard", "Reproducible build"): check(w in text, f"still done: {w}")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
