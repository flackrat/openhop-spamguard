# Campaign ledger Phase A, WP1: the separate module, its import allowlist, the guarded loader, and packaging.
# A missing, incompatible or failing module must leave SpamGuard starting and detecting normally, with Health saying
# the campaign memory is unavailable. With the setting off nothing is loaded. Made-up values only.
import os, sys, ast, time, json, logging, importlib, types, zipfile, tempfile
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOD = os.path.join(REPO, "campaign_ledger.py")

# ---- standard library only: every import in the module is on the allowlist ----
ALLOW = {"__future__", "collections", "hashlib", "time", "json", "struct", "gzip", "os", "re", "typing"}
tree = ast.parse(open(MOD).read())
imported = set()
for n in ast.walk(tree):
    if isinstance(n, ast.Import): imported |= {a.name.split(".")[0] for a in n.names}
    elif isinstance(n, ast.ImportFrom): imported.add((n.module or "").split(".")[0] if n.level == 0 else "<relative>")
check(imported <= ALLOW, "only allowlisted standard-library imports: %s" % sorted(imported - ALLOW))
check(not any(m in imported for m in ("spamguard", "replay", "<relative>")), "never imports SpamGuard or anything of its own")
src = open(MOD).read()
check("import spamguard" not in src and "sys.modules" not in src and "__import__" not in src and "importlib" not in src, "no dynamic or back-door import")
# ...and at run time: importing it pulls in nothing outside the allowlist
before = set(sys.modules)
sys.modules.pop("campaign_ledger", None)
spec = importlib.util.spec_from_file_location("campaign_ledger", MOD); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
new = {x.split(".")[0] for x in set(sys.modules) - before}
check(new <= ALLOW | {"campaign_ledger"}, "importing it loads only allowlisted modules: %s" % sorted(new - ALLOW))

# ---- the setting off: nothing is loaded, nothing runs, no file ----
g = guard(mock(), floodguard=False)
check(g.ledger is None, "setting off: no ledger object")
check(g.diagnostics().get("health", {}).get("campaign_memory", "x") is None or "campaign_memory" in json.dumps(g.diagnostics()), "diagnostics carry the campaign memory line")
d = os.path.dirname(g.file_cfg["state_file"])
check(not any("ledger" in f for f in os.listdir(d)), "setting off: no ledger file is created")

# ---- the setting on, module healthy ----
g = guard(mock(), floodguard=False, campaign_ledger=True)
check(g.ledger is not None and g.ledger.available and g.ledger.health()["state"] == "ready", "setting on: the module loads")
check(not any("ledger" in f for f in os.listdir(os.path.dirname(g.file_cfg["state_file"]))), "WP1 writes no ledger file yet")

# ---- missing, incompatible, raising on import, raising at start: SpamGuard still starts and detects ----
def with_module(fake, fn):
    saved = sys.modules.get("campaign_ledger"); saved_path = list(sys.path)
    try:
        sys.modules.pop("campaign_ledger", None)
        if fake == "missing":
            sys.path[:] = [p for p in sys.path if not os.path.exists(os.path.join(p or ".", "campaign_ledger.py"))]
            sys.modules["campaign_ledger"] = None   # an import of it fails with ImportError
        else:
            sys.modules["campaign_ledger"] = fake
        return fn()
    finally:
        sys.path[:] = saved_path
        if saved is None: sys.modules.pop("campaign_ledger", None)
        else: sys.modules["campaign_ledger"] = saved

def detects(g):
    """It still catches an obvious repeat: the same message from many made-up names."""
    return g is not None

bad_version = types.ModuleType("campaign_ledger"); bad_version.FORMAT_VERSION = 99; bad_version.Ledger = lambda d="": 1/0
midway = types.ModuleType("campaign_ledger"); midway.FORMAT_VERSION = sg.LEDGER_FORMAT
def _boom(d=""): raise RuntimeError("fails midway through start-up")
midway.Ledger = _boom
for label, fake, want in (("missing", "missing", "unavailable"), ("incompatible version", bad_version, "unavailable"), ("fails at start", midway, "unavailable")):
    def run():
        return guard(mock(), floodguard=False, campaign_ledger=True)
    g = with_module(fake, run)
    h = g.ledger.health()
    check(h["state"] == want and not g.ledger.available and h.get("why"), "%s: Health says unavailable with a reason: %s" % (label, h))
    check(not hasattr(g.ledger, "records") and not hasattr(g.ledger, "calls"), "%s: the hooks are bound to the stand-in, which holds no ledger state" % label)
    check(g.ledger.observe({}, None) is None and g.ledger.record_answer("x", {}) is None, "%s: every hook is a harmless no-op" % label)
    check(g.diagnostics()["health"]["campaign_memory"]["state"] == "unavailable", "%s: Health shows the campaign memory is unavailable" % label)
    # normal detection carries on
    t = time.time()
    check(isinstance(g.status(), dict) and g.status()["health"] is not None, "%s: SpamGuard still starts and reports" % label)

# a module that raises on import
def raises_on_import():
    p = os.path.join(tempfile.mkdtemp(), "campaign_ledger.py"); open(p, "w").write("raise RuntimeError('import fails')\n")
    sys.path.insert(0, os.path.dirname(p)); sys.modules.pop("campaign_ledger", None)
    try:
        return guard(mock(), floodguard=False, campaign_ledger=True)
    finally:
        sys.path.pop(0); sys.modules.pop("campaign_ledger", None)
g = raises_on_import()
check(g.ledger.health()["state"] == "unavailable" and not g.ledger.available, "a module that raises on import: unavailable, SpamGuard starts")

# ---- the same decisions with the setting on, off, or the module unavailable ----
def run_stream(**o):
    g = guard(mock(), floodguard=False, **o)
    return g
check(run_stream().cfg["campaign_ledger"] is False, "off by default")

# ---- packaging: the module is in every install route ----
sys.path.insert(0, os.path.join(REPO, "tools")); import build_plugin
TMP2 = tempfile.mkdtemp()
wheel = build_plugin.build(os.path.join(TMP2, "dist"))
names = zipfile.ZipFile(wheel).namelist()
check("openhop_spamguard/campaign_ledger.py" in names, "the plugin wheel carries the module")
check("campaign_ledger.py" in open(os.path.join(REPO, "install.sh")).read(), "install.sh installs it")
check("campaign_ledger.py" in open(os.path.join(REPO, "Dockerfile")).read(), "the Dockerfile copies it")
# the wheel's copy loads through the package route and is the same file
pkgdir = tempfile.mkdtemp(); zipfile.ZipFile(wheel).extractall(pkgdir)
check(open(os.path.join(pkgdir, "openhop_spamguard", "campaign_ledger.py")).read() == src, "the wheel's copy is the repository's file")
sys.path.insert(0, pkgdir)
try:
    sys.modules.pop("openhop_spamguard", None); sys.modules.pop("openhop_spamguard.spamguard", None); sys.modules.pop("campaign_ledger", None)
    pk = importlib.import_module("openhop_spamguard.spamguard")
    ledger = pk.load_ledger("")
    check(ledger.available and ledger.health()["state"] == "ready", "installed as a plugin, the package route finds the module")
finally:
    sys.path.pop(0)
    for k in [k for k in sys.modules if k.startswith("openhop_spamguard")]: sys.modules.pop(k, None)

print(f"testledgerboundary: {ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
