# The Pi's clock is set back (a power cut with no internet, say): new packets are still read, each one once, whatever
# openHop still lists from "later". openHop's clock running fast on another machine is something else and still works.
import sys, logging, random
from harness import *
logging.disable(50)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
real = time.time; OFF = [0.0]; time.time = lambda: real() + OFF[0]
WORDS = ("granite", "slate", "marble", "basalt", "gravel", "pebble", "chalk", "flint")
def add(m, who, n=1, fast=0.0):
    for i in range(n):
        m.add(who, f"{WORDS[len(m.packets) % 8]} number {len(m.packets)} on the ridge", ["A1", "B2"]); m.packets[-1]["timestamp"] += fast
def fill(m, n, every):
    """n packets already in openHop's list, the last one a moment ago"""
    now = time.time()
    for i in range(n):
        m.packets.append({"id": len(m.packets) + 1, "timestamp": now - (n - i) * every, "type": 4, "payload": "00", "packet_hash": f"{len(m.packets):016x}", "original_path": "[]"})
got = lambda g, who: [e.text for e in g.events if e.sender == who]
def polls(g, n=1):
    for _ in range(n): g.poll_once(); OFF[0] += 3
for back in (20, 45, 70, 120, 1200, 5000, 40000):
    for restart in (False, True):
        for busy in (30, 900):   # few or many packets left from before (more than one page of them)
            OFF[0] = 0; m = mock(); g = guard(m, floodguard=False); fill(m, busy, min(6.0, 7000 / busy)); add(m, "Ann Hill"); polls(g, 4)
            OFF[0] -= back
            if restart: save_now(g); g = sg.SpamGuard(dict(g.file_cfg))
            polls(g, 2)
            for k in range(12): add(m, "Bo Dale"); polls(g)
            t = got(g, "Bo Dale"); check(len(t) == 12 and len(set(t)) == 12, f"set back {back} s, {busy} packets from before{', restarted' if restart else ''}: {len(set(t))} of 12 read")
            check(g.last_packet_ts <= time.time() + g.CURSOR_AHEAD + 1, f"and the reading point stays near now ({back})")
# when the clock catches up with where it was, nothing is read twice or lost
OFF[0] = 0; m = mock(); g = guard(m, floodguard=False); fill(m, 40, 5); polls(g, 3); add(m, "Ann Hill", 3); polls(g, 2); OFF[0] -= 90
for k in range(60): add(m, "Bo Dale"); polls(g)
check(len(got(g, "Bo Dale")) == len(set(got(g, "Bo Dale"))) == 60 and len(got(g, "Ann Hill")) == 3, f"through the moment it catches up: {len(got(g, 'Bo Dale'))} of 60")
# set back twice
OFF[0] = 0; m = mock(); g = guard(m, floodguard=False); fill(m, 40, 5); polls(g, 3); OFF[0] -= 600
for k in range(5): add(m, "Bo Dale"); polls(g)
OFF[0] -= 600
for k in range(5): add(m, "Bo Dale"); polls(g)
check(len(set(got(g, "Bo Dale"))) == 10, "set back twice")
# set forward, and a small correction either way
for step in (-10, 10, 600, 90000):
    OFF[0] = 0; m = mock(); g = guard(m, floodguard=False); fill(m, 40, 5); polls(g, 3); OFF[0] += step
    for k in range(6): add(m, "Bo Dale"); polls(g)
    check(len(set(got(g, "Bo Dale"))) == 6, f"moved by {step} s")
# openHop on another machine, its clock fast: a packet now and then, with nothing new in between
for fast in (50, 300, 7200):
    OFF[0] = 0; m = mock(); g = guard(m, floodguard=False); fill(m, 700, 5)
    for p in m.packets: p["timestamp"] += fast
    polls(g, 3)
    for k in range(12): add(m, "Cy Moss", fast=fast); polls(g, 1 + k % 4)
    check(len(set(got(g, "Cy Moss"))) == 12, f"openHop {fast} s fast: {len(set(got(g, 'Cy Moss')))} of 12 read")
    # ...and then put right
    for k in range(12): add(m, "Di Fell"); polls(g, 2)
    polls(g, 9)   # it can take half a minute to notice
    check(len(set(got(g, "Di Fell"))) == 12, f"put right again ({fast} s): {len(set(got(g, 'Di Fell')))} of 12")
# one odd time far ahead
OFF[0] = 0; m = mock(); g = guard(m, floodguard=False); fill(m, 40, 5); polls(g, 3); add(m, "Ed Rook", fast=9e8); polls(g, 2)
for k in range(8): add(m, "Bo Dale"); polls(g)
check(len(set(got(g, "Bo Dale"))) == 8 and g._late_until <= time.time() + g.LATE_RECHECK, "one packet stamped years ahead hides nothing")
# openHop's list started again from number one, and one that doesn't number its rows
OFF[0] = 0; m = mock(); g = guard(m, floodguard=False); fill(m, 400, 5); polls(g, 3); m.packets.clear(); OFF[0] += 5
for k in range(6): add(m, "Bo Dale"); polls(g)
check(len(set(got(g, "Bo Dale"))) == 6, "a fresh openHop database")
OFF[0] = 0; m = mock(); g = guard(m, floodguard=False); fill(m, 40, 5); polls(g, 3)
for k in range(6):
    add(m, "Bo Dale"); m.packets[-1]["id"] = None; polls(g)
check(len(set(got(g, "Bo Dale"))) == 6, "rows with no number")
# an ordinary day costs nothing extra
OFF[0] = 0; m = mock(); g = guard(m, floodguard=False); fill(m, 40, 5); polls(g, 3); n = m.filtered_calls
for k in range(10): add(m, "Bo Dale"); polls(g)
check(m.filtered_calls - n == 10, f"one request a check, as before ({m.filtered_calls - n} in 10)")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
