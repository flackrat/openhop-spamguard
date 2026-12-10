# 6.70.0: the intelligence/enforcement boundary, as a permanent test. Intelligence only observes: the section of spamguard.py
# between INTELLIGENCE-BEGIN and INTELLIGENCE-END must be plain data and plain functions with no way to reach holds, trusted
# names, settings, FloodGuard, allow lists, files or the network, and no rule- or hold-building code may use it. The checker
# is itself tested with deliberate violations, so a weakened check cannot pass quietly.
import ast, os, sys, copy, logging, json
from harness import *
logging.disable(logging.WARNING)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
SRC = open(sg.__file__).read()
FORBIDDEN = {"self", "cls", "SpamGuard", "blocks", "_add_block", "allow_senders", "allow_texts", "allow_hops", "known", "trust_on", "cfg", "file_cfg",
             "apply_settings", "sync_policy", "sync_pending", "_sync_plan", "fg_decide", "fg_can_act", "floodguard", "rule_ids", "labels",
             "build_rule_sets", "_build_main", "_build_gated", "_build_flood", "_known_rule", "known_list", "lockdown_pass", "suppressed",
             "evidence", "ev", "note", "_save_state", "open", "os", "sys", "subprocess", "socket", "urllib", "http", "requests", "shutil",
             "exec", "eval", "compile", "__import__", "setattr", "delattr", "globals", "locals", "vars", "getattr"}
def section(src):
    a = src.index("# INTELLIGENCE-BEGIN"); b = src.index("# INTELLIGENCE-END")
    return src[a:b]
def violations(text):
    """Everything in the text that could reach enforcement, state, files or the network."""
    out = []
    tree = ast.parse(text)
    for n in ast.walk(tree):
        if isinstance(n, (ast.Import, ast.ImportFrom)): out.append("import")
        if isinstance(n, (ast.Global, ast.Nonlocal)): out.append("global state")
        if isinstance(n, ast.ClassDef): out.append("class " + n.name)
        if isinstance(n, ast.Name) and n.id in FORBIDDEN: out.append("name " + n.id)
        if isinstance(n, ast.Attribute) and n.attr in FORBIDDEN: out.append("attribute " + n.attr)
        if isinstance(n, (ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Delete)):
            tg = n.targets if isinstance(n, (ast.Assign, ast.Delete)) else [n.target]
            for t in tg:
                if isinstance(t, (ast.Attribute, ast.Subscript)):
                    base = t
                    while isinstance(base, (ast.Attribute, ast.Subscript)): base = base.value
                    if not (isinstance(base, ast.Name) and base.id in ("out", "left", "r", "d")):   # only local scratch names
                        out.append("writes to something outside the function")
    return out
sec = section(SRC)
check(not violations(sec), "the intelligence section reaches nothing it should not: %s" % violations(sec))
# the checker fires on deliberate violations
for bad, label in (("def f(self):\n    self.blocks.clear()\n", "self and blocks"), ("import os\n", "an import"), ("def f(x):\n    x.allow_senders.add('a')\n", "allow list"),
                   ("def f():\n    open('x','w')\n", "opening a file"), ("def f(g):\n    g._add_block('a')\n", "adding a hold"),
                   ("def f(g):\n    g.cfg['mode']='monitor'\n", "changing a setting"), ("def f(g):\n    g.floodguard = None\n", "FloodGuard"),
                   ("def f(g):\n    g.known['a']=1\n", "trusted names"), ("class K:\n    pass\n", "a class"), ("X = []\ndef f():\n    global X\n    X = [1]\n", "global state"),
                   ("def f(g):\n    g.sync_policy()\n", "writing rules"), ("def f(g):\n    g.lockdown_pass['a']=1\n", "the lockdown pass"),
                   ("def f():\n    return eval('1')\n", "eval"), ("def f(x):\n    x.rules[0] = 1\n", "writing to something else")):
    check(bool(violations(bad)), f"the check catches a deliberate violation: {label}")
check(not violations("def f(x):\n    out = []\n    out.append(x)\n    return out\n"), "and does not fire on plain code")

# no code that builds rules, decides holds or changes settings uses the intelligence section
INTEL = {"FINDING_KINDS", "FINDING_SOURCES", "FINDING_COMPLETENESS", "FINDING_DISPOSITIONS", "INTEL_RETENTION_DAYS", "FINDING_FIELDS",
         "evidence_completeness", "finding_problems", "finding_expired", "finding_supported"}
tree = ast.parse(SRC)
users = []
for cls in [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "SpamGuard"]:
    for fn in [n for n in cls.body if isinstance(n, ast.FunctionDef)]:
        used = {n.id for n in ast.walk(fn) if isinstance(n, ast.Name)} & INTEL
        if used: users.append((fn.name, sorted(used)))
enforcing = ("_build", "build_rule_sets", "_sync", "sync_", "fg_", "block_matches", "_add_block", "apply_settings", "decide", "gated", "_known_rule",
             "learn_sender", "is_known", "_expire_blocks", "_lockdown_pass", "known_list", "rule_action", "_trusted_on_rules")
bad_users = [u for u in users if any(u[0].startswith(p) or p in u[0] for p in enforcing)]
check(not bad_users, "no rule-building, hold-deciding or settings code uses the intelligence section: %s" % bad_users)
for fn in [n for n in tree.body if isinstance(n, ast.FunctionDef)]:
    if fn.name in INTEL or fn.name.startswith("_"): continue
    if {n.id for n in ast.walk(fn) if isinstance(n, ast.Name)} & INTEL and "intelligence" not in fn.name:
        check(False, f"module function {fn.name} uses the intelligence section")

# behaviour: using every function changes nothing about enforcement
m = mock(); g = guard(m, floodguard=True); g.apply_settings({"mode": "protect"})
g.last_sync = 0; g.sync_pending = True; g.poll_once()
g._add_block("text:abc def ghi jkl mno", "text", "abc def ghi jkl mno", "test", "manual", ttl=3600)
g.last_sync = 0; g.sync_pending = True; g.poll_once()
def snap():
    main, tail = g.build_rule_sets()
    return json.dumps([main, tail, sorted(g.blocks), sorted(g.known), sorted(g.allow_senders), sorted(g.trust_on), g.cfg, g.lockdown_pass,
                       g.fg_status() if hasattr(g, "fg_status") else None, m.policy["policy_engine"]["rules"]], sort_keys=True, default=str)
before = snap()
GOOD = {"id": "f1", "kind": "domain", "source": "evidence_log", "period_start": 1000.0, "period_end": 2000.0, "observations": 12,
        "completeness": "complete", "alternatives": ["shared by an unrelated group"], "expires": 2000.0 + 86400, "disposition": "open",
        "supporting": ["a", "b", "c"], "min_support": 2, "superseded_by": None, "note": ""}
for f in (GOOD, {}, None, "x", 5, {"id": "x"}, dict(GOOD, expires=1.0), dict(GOOD, alternatives=[]), dict(GOOD, kind="verdict")):
    sg.finding_problems(copy.deepcopy(f)); sg.finding_expired(f if isinstance(f, dict) else {}, 5.0); sg.finding_supported(f if isinstance(f, dict) else {}, ["a"])
sg.evidence_completeness(1, 3)
check(snap() == before, "running every intelligence function changes no rule, hold, trusted name, setting, FloodGuard state or openHop policy")

# the contract itself
check(sg.finding_problems(GOOD) == [], "a well formed finding passes: %s" % sg.finding_problems(GOOD))
def bad(**k): return sg.finding_problems(dict(GOOD, **k))
check(bad(kind="person") and bad(source="guess") and bad(completeness="certain"), "unknown kind, source or completeness is refused")
check(bad(alternatives=[]) and bad(alternatives=[""]) and bad(alternatives="x"), "a finding must carry an alternative explanation")
check(bad(expires=2000.0) and bad(expires=1500.0) and bad(expires=None), "a finding must expire after its observation period")
check(bad(expires=2000.0 + 31 * 86400) and not bad(expires=2000.0 + 30 * 86400), "a finding is kept at most 30 days")
check(bad(period_start=3000.0) and bad(period_start="x") and bad(observations=-1) and bad(observations=True), "a bad period or count is refused")
check(bad(disposition="blamed") and bad(extra="x") and bad(note="x" * 201) and bad(min_support=0), "an unknown disposition, field, long note or zero support is refused")
check(sg.finding_problems({k: v for k, v in GOOD.items() if k != "id"}) and sg.finding_problems(None) and sg.finding_problems([]), "missing id or non-record is refused")
check(sg.evidence_completeness(3, 3) == "complete" and sg.evidence_completeness(2, 3) == "partial" and sg.evidence_completeness(0, 3) == "insufficient" and sg.evidence_completeness(1, 0) == "insufficient",
      "completeness measures evidence, not spam likelihood")
check(not sg.finding_expired(GOOD, 2500.0) and sg.finding_expired(GOOD, GOOD["expires"]) and sg.finding_expired({}, 0), "expiry")
check(sg.finding_supported(GOOD, []) and sg.finding_supported(GOOD, ["a"]) and not sg.finding_supported(GOOD, ["a", "b"]),
      "deleting observations ends a finding that no longer has enough behind it")
check(sg.INTEL_RETENTION_DAYS == {"observation": 7, "finding": 30, "relationship": 30, "note": 90}, "separate retention for each kind of record")
print(f"{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
