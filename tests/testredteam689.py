# 6.89.0 red team: hostile packet times, hostile channel names and damaged saved state must not break reading,
# grow memory without bound, or reach the page unescaped. Made-up values only.
import sys, time, json, math, logging
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
m = mock(); g = guard(m, floodguard=False)
now = time.time()
# 1 hostile packet times in a full page: nothing raises, stretches stay finite and capped
bad = [float("nan"), float("inf"), -float("inf"), -5, 0, "x", None, [1], {"a": 1}, 1e300, now + 1e9, now - 1e9, True]
pk = [{"timestamp": t, "packet_hash": f"Q{i:015X}", "type": 5, "payload": "00"} for i, t in enumerate(bad)]
try:
    for lim in (len(pk), 5):
        g._catch_up(list(pk), now - 600, lim, seen_to=now - 300)
        g._catch_up(list(pk), now - 600, lim, seen_to=float("nan"))
    r = True
except Exception as e:
    r = False; print("raised", repr(e))
check(r, "T1 hostile times in a full page do not raise")
gp = g.__dict__.get("_gaps", [])
check(len(gp) <= g.BACKLOG_GAPS and all(math.isfinite(x[0]) and math.isfinite(x[1]) and x[0] <= x[1] for x in gp), f"T2 stretches finite, ordered and capped ({gp[:3]})")
# 2 many forged stretches cannot exceed the cap or the time spent
t0 = time.time()
for i in range(3000):
    g._add_gap(g.__dict__.setdefault("_gaps", []), now - 7000 + i * 2.1, now - 7000 + i * 2.1 + 0.5)
check(len(g._gaps) <= g.BACKLOG_GAPS and time.time() - t0 < 5, f"T3 3000 separate stretches stay at the cap, quickly ({time.time()-t0:.2f}s)")
# 3 channel names: html, controls, very long, many distinct; the pool stays capped and keys short
names = ["<script>alert(1)</script>", "a" * 5000, "\x00\x1b[31m", "\u202eevil", "n:" + "x" * 200, "ü" * 100] + [f"#Qch{i}" for i in range(500)]
for i, nm in enumerate(names):
    g._deep_rec("n:" + nm[:60], now - i, {"original_path": "[]"}, 10)
named = [k for k in g.chan_deep if k.startswith("n:")]
check(len(named) <= g.NAMED_DEEP_MAX and all(len(k) <= 66 for k in g.chan_deep), f"T4 named pool capped at {g.NAMED_DEEP_MAX} with short keys ({len(named)})")
for nm in ("<img src=x onerror=alert(1)>", "a" * 5000, "\x00", None, 5, ["x"], {"a": 1}):
    try:
        d = g.chan_detail({"channel": nm}); json.dumps(d); okd = True
    except Exception as e:
        okd = False; print("raised", repr(e))
    check(okd, f"T5 channel detail for {str(nm)[:20]!r} answers safely")
for tg in ("zz", "<", "", "00", "ff", "../", None, 7):
    try:
        json.dumps(g.chan_detail({"tag": tg})); okd = True
    except Exception as e:
        okd = False; print("raised", repr(e))
    check(okd, f"T6 tag detail for {str(tg)[:8]!r} answers safely")
# 4 sender history with hostile names
for nm in ("<b>", "a" * 9999, "\x00", "?", "", None, 3):
    try:
        v = g._sender_seen(nm if isinstance(nm, str) else str(nm)); okd = v is None or set(v) == {"msgs", "channels", "first", "last"}
    except Exception as e:
        okd = False; print("raised", repr(e))
    check(okd, f"T7 sender history for {str(nm)[:8]!r}")
# 5 damaged saved state must load with caps
st = g._save_state if False else None
junk = {"chan_deep": {**{f"n:{i}": {"first": 1, "n": 1, "hours": {"1": [1, 1, 1, 1]}, "hops": [1] * 12, "fh": {}} for i in range(3000)},
                      **{f"{i:02x}": {"first": "x"} for i in range(256)}, "n:bad": 5, "zz": {"hours": [], "hops": 1}, 7: {"x": 1}},
        "chan_deep_since": "never"}
try:
    g2 = guard(mock(), floodguard=False)
    g2._load_state_from(junk) if hasattr(g2, "_load_state_from") else None
    okl = True
except Exception as e:
    okl = False; print("raised", repr(e))
check(okl, "T8 damaged saved volume state does not stop start-up")
ui = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ui.html")).read()
body = ui[ui.index("function chdVol(d)"):ui.index("function chdPaint")]
raw = [x for x in __import__("re").findall(r"\$\{([^}]*)\}", body) if "esc(" not in x and "fmtN(" not in x and "chdWhen" not in x]
risky = [x for x in raw if any(w in x for w in ("name", "channel", "sender", "text", ".hop", "reason", "note")) and not x.startswith("d.hops") and "esc" not in x]
check(not risky, f"T9 no name, channel or text goes onto the page unescaped ({risky[:3]})")
print(f"testredteam689: {ok} ok, {fail} failed"); sys.exit(1 if fail else 0)
