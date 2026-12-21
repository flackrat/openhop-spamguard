# 6.90.0: a real restart in the middle of catching up. The state is saved to disk and a new SpamGuard is built from that
# file (not from a fresh harness guard, which clears it): the reading marker is not saved, so the whole window is read
# again, the unread stretches are rebuilt and every packet is processed once. Also the page figures for recovered and
# left-out time. Made-up names only.
import sys, logging, time, json
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
m = mock(); N = 3000
for i in range(N):
    m.add(f"Qr{i:05d} Qx", f"Evening all, report {i} from the hill", ["4C", "2F"], ago=3300 - i * 1.1)
g = guard(m, floodguard=False, fetch_limit=500)
for _ in range(3): g.poll_once()
check(g.__dict__.get("_gaps"), "S1 a backlog is outstanding before the restart")
check(g.last_packet_ts is not None, "S2 a reading marker is held while running")
g._save_state(force=True)
sf = g.cfg["state_file"]
check(any(os.path.exists(p) for p in sg.state_candidates(sf)), "S3 the state file really exists on disk")
saved = read_state(sf)
check("last_packet_ts" not in json.dumps(saved) and "_gaps" not in saved, "S4 neither the marker nor the unread list is saved")
g2 = sg.SpamGuard(dict(g.cfg))   # a real restart: same state file, nothing cleared
check(g2.last_packet_ts is None and not g2.__dict__.get("_gaps"), "S5 the new guard starts with no marker and no list")
for _ in range(200):
    g2.poll_once()
    if g2.last_packet_ts is not None and not g2.__dict__.get("_gaps"): break
got = [e.sender for e in g2.events if str(e.sender).startswith("Qr")]
check(not g2.__dict__.get("_gaps"), "S6 the new guard finished reading")
check(len(set(got)) == len(got), f"S7 nothing processed twice ({len(got)} events, {len(set(got))} names)")
check(len(set(got)) >= int(0.99 * N), f"S8 the whole window was read after the restart ({len(set(got))} of {N})")
check(g2.last_packet_ts is not None and g2.last_packet_ts >= max(p["timestamp"] for p in m.packets) - 1, "S9 the marker ends at the newest packet")
# figures shown on the page
cu = g2.health()["catch_up"]
check(cu["recovered_s"] > 0 and cu["waiting"] == 0 and isinstance(cu["left_out_s"], dict), f"S10 health says time was recovered, none waiting ({cu})")
g2.__dict__["_gaps"] = [[time.time() - 600, time.time() - 60, 0]]
g2.__dict__["_left_out"] = {"older than the reading window": 125.0}
cu = g2.health()["catch_up"]
check(cu["waiting"] == 1 and 500 <= cu["waiting_s"] <= 560 and cu["left_out_s"] == {"older than the reading window": 125}, f"S11 still-to-read and left-out figures ({cu})")
ui = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ui.html")).read()
check("Catching up on older packets" in ui and "Read after a gap since SpamGuard started" in ui and "Left out as too old or unreadable" in ui, "S12 the page has all three lines")
print(f"testrestart690: {ok} ok, {fail} failed"); sys.exit(1 if fail else 0)
