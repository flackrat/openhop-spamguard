# 6.89.0: each message in the answer list says how much SpamGuard has heard under that name (counts only), and that a
# name is as sent, not verified. Made-up names only.
import sys, logging, time, json
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
m = mock()
for i in range(5): m.add("Qh00001 Qx", f"Morning all, report {i} from the hill", ["A7", "2F"], ago=3000 - i * 300)
for i in range(6): m.add(f"Qs{i:05d} Qx", "FREE PRIZE claim now at the usual place today", ["C4", "9D", "E1"], ago=60 - i)
g = guard(m); g.cfg["review_missed"] = True; g.poll_once(); g.poll_once()
rows = g.quarantine({"status": "all"})["rows"]
hill = [r for r in rows if r["sender"] == "Qh00001 Qx"]
check(hill and hill[0].get("seen") and hill[0]["seen"]["msgs"] >= 5 and hill[0]["seen"]["channels"] >= 1, f"R1 a name heard before shows its counts: {hill[0].get('seen') if hill else None}")
check(hill[0]["seen"]["first"] <= hill[0]["seen"]["last"], "R2 first heard is not after last heard")
check(all("seen" in r for r in rows), "R3 every row carries the field")
check("Qb" not in json.dumps([r.get("seen") for r in rows]) and all(set((r["seen"] or {})) <= {"msgs", "channels", "first", "last"} for r in rows), "R4 counts and times only, no names or text")
check(g._sender_seen("?") is None and g._sender_seen("") is None and g._sender_seen("Qnobody Qx") is None, "R5 an unknown or missing name has none")
ui = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ui.html")).read()
check("Name as sent · identity unverified" in ui and "Signed by your trusted key" in ui and "r.seen.msgs" in ui, "R6 the card says the name is not verified and shows the counts")
# carried-over trust shows on the People page; catching up shows in health; retired helpers are gone
g.trust_events.append({"sender": "Qh00001 Qx", "channel": "Public", "ts": time.time() - 9000, "how": "channel", "packet": "", "revoked": None, "why": None, "carried": True, "reason": "unknown"})
rowsp = g.people({"limit": 50})["rows"] if isinstance(g.people({"limit": 50}), dict) and "rows" in g.people({"limit": 50}) else []
pp = [r for r in rowsp if r["name"] == "Qh00001 Qx"]
check(pp and pp[0].get("carried") is True and all(r.get("carried") is False for r in rowsp if r["name"] != "Qh00001 Qx"), "R7 trust carried over from an older version is flagged")
g.trust_events[-1]["revoked"] = time.time()
check(not any(r.get("carried") for r in g.people({"limit": 50})["rows"]), "R8 and not once it has been ended")
g.__dict__["_gaps"] = [[time.time() - 600, time.time() - 60, 0]]
cu = g.health()["catch_up"]
check(cu["waiting"] == 1 and 500 <= cu["waiting_s"] <= 560, f"R9 health says how much is still to read ({cu})")
check("Catching up on older packets" in ui and 'aria-label="Channel volume"' in ui and "Carried over" in ui, "R10 the page shows the note, the tag and the label")
check(not hasattr(g, "route_status") and not hasattr(g, "route_check_plan"), "R11 the retired route helpers are gone")
print(f"testreviewcard689: {ok} ok, {fail} failed"); sys.exit(1 if fail else 0)
