# 6.70.0: the release gate (tools/release_gate.py) is tested on its own. It must wait while tests run, release only on a
# completed success, and stop (fail closed) on a failure, a cancelled run, a run that never appears, errors reading the
# result, or a timeout. A re-run that passes is the newest result and releases. A fake `gh` stands in for GitHub.
import os, sys, stat, tempfile, subprocess
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import release_gate as rg
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
def seq(*items):
    it = iter(items)
    def read():
        v = next(it)
        if isinstance(v, Exception): raise v
        return v
    return read
def run(read, polls=150, errs=5):
    said = []; slept = []
    rc = rg.gate(read, sleep=lambda s: slept.append(s), say=said.append, max_polls=polls, max_errors=errs)
    return rc, said, slept

# reading words
check(rg.classify("completed success") == "pass", "a completed success passes")
for r in ("completed failure", "completed cancelled", "completed skipped", "completed timed_out", "completed neutral", "completed null", "completed action_required"):
    check(rg.classify(r) == "fail", f"{r} stops the release")
for r in ("queued null", "in_progress null", "waiting null", "null null", "none", "", "weird words"):
    check(rg.classify(r) == "wait", f"{r!r} keeps waiting")

# gate behaviour
rc, said, slept = run(seq("completed success"))
check(rc == 0 and not slept, "tests already passed: release at once")
rc, said, slept = run(seq("queued null", "in_progress null", "in_progress null", "completed success"))
check(rc == 0 and slept == [60, 60, 60], "waits a minute at a time while tests run, then releases: %s" % slept)
rc, _, _ = run(seq("in_progress null", "completed failure"))
check(rc == 1, "a failed run stops the release")
rc, _, _ = run(seq("in_progress null", "completed cancelled"))
check(rc == 1, "a cancelled run stops the release")
rc, said, _ = run(seq(*(["null null"] * 5)), polls=5)
check(rc == 1 and "not releasing" in said[-1], "a run that never appears times out and stops: %s" % said[-1])
rc, _, _ = run(seq(*(["in_progress null"] * 4)), polls=4)
check(rc == 1, "tests that never finish time out and stop")
# a re-run that passes: the newest reading is what counts
rc, _, _ = run(seq("completed failure"))
check(rc == 1, "the failed first attempt alone stops the release")
rc, _, _ = run(seq("in_progress null", "completed success"))
check(rc == 0, "the re-run that passes releases")
# errors reading the result
rc, said, _ = run(seq(*[RuntimeError("HTTP 502")] * 5))
check(rc == 1 and any("Cannot read" in s for s in said), "five read errors in a row stop the release")
rc, _, _ = run(seq(RuntimeError("HTTP 502"), RuntimeError("HTTP 502"), "in_progress null", RuntimeError("x"), "completed success"))
check(rc == 0, "a few read errors with a good reading between them still release on a pass")
rc, _, _ = run(seq(*([RuntimeError("e")] * 4 + ["in_progress null"] + [RuntimeError("e")] * 4 + ["in_progress null"])), polls=10)
check(rc == 1, "errors that never recover, even with readings between, end in a stop (timeout)")
rc, _, _ = run(seq(RuntimeError("e"), "completed failure"))
check(rc == 1, "an error then a failure stops")
rc, _, _ = run(seq(*[Exception("boom")] * 5), errs=3)
check(rc == 1, "any kind of error counts")

# the real command, with a fake gh
d = tempfile.mkdtemp()
fake = os.path.join(d, "gh")
open(fake, "w").write('#!/bin/sh\ncase "$FAKE_GH" in\n ok) echo "completed success";;\n bad) echo "completed failure";;\n err) echo "HTTP 500" >&2; exit 1;;\n none) echo "null null";;\nesac\n')
os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
def cli(mode, *args):
    env = dict(os.environ, PATH=d + os.pathsep + os.environ["PATH"], FAKE_GH=mode)
    return subprocess.run([sys.executable, os.path.join(ROOT, "tools", "release_gate.py")] + (list(args) or ["owner/repo", "abc123"]), env=env, capture_output=True, text=True, timeout=60)
check(cli("ok").returncode == 0, "the command releases on a success")
check(cli("bad").returncode == 1, "the command stops on a failure")
check(cli("ok", "owner/repo").returncode == 1 and cli("ok", "", "").returncode == 1, "the command needs a repository and a commit")
wf = open(os.path.join(ROOT, ".github", "workflows", "release.yml")).read()
check("tools/release_gate.py" in wf and "tests.yml/runs" not in wf, "the workflow uses the tested script")
print(f"{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
