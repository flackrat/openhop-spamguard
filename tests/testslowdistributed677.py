# 6.77.0 assurance: a slow, sparse drip over three days with two quiet spells of ten hours, from new made-up names,
# measured to see whether what was learnt survives the quiet. (Based on testslowdripvaried.) Regulars must not be held;
# the drip figures per day are printed and the last day must still be cut by at least half. Made-up data only.
# 6.66.0 assurance: a varied slow drip. One promotion, a message every few minutes for eight hours, each one
# reworded and from a new made-up name through varying routes, while 12 regulars chat in near-unique sentences.
# Judged by openHop's real policy engine. Regulars must not be held (3% or less) and the drip must be cut off
# once SpamGuard has learnt it: the last two hours must stop at least half of it. The first-hour figure is printed,
# not judged. Made-up data only.
import sys, os, json, time as _time, random, string, logging, tempfile
from harness import sg, Mock, enc
logging.disable(logging.WARNING)
from repeater.policy_engine import PolicyEngine
CLOCK = [1797000000.0]
_time.time = lambda: CLOCK[0]
R = random.Random(41)
KEY = sg.PUBLIC_CHANNEL_KEY
def payload(raw):
    return bytes.fromhex(enc(None, None, sent=int(CLOCK[0]), raw=raw.encode()))
m = Mock(0)
st = os.path.join(tempfile.mkdtemp(prefix="sgdrip-"), "state.json")
g = sg.SpamGuard({"openhop_url": f"http://127.0.0.1:{m.srv.server_address[1]}", "api_key": "t", "state_file": st, "evidence_log": False})
g.apply_settings({"mode": "monitor"})
def decide(raw, path):
    pl = payload(raw)
    class P:
        def __init__(s): s.payload = bytearray(pl); s.transport_codes = [0, 0]
        def get_path_hashes_hex(s): return path
        def get_payload_type(s): return 5
        def get_payload(s): return s.payload
    return PolicyEngine(m.policy["policy_engine"]).evaluate(P(), {"payload_type": 5, "hop_count": len(path)}).action
def add(raw, path):
    m.packets.append({"id": len(m.packets) + 1, "timestamp": CLOCK[0], "type": 5, "payload": payload(raw).hex(),
                      "packet_hash": os.urandom(8).hex(), "original_path": json.dumps(path)})
names = "Amy Ben Cal Dee Eli Fay Gus Hal Ivy Jon Kim Lou".split()
regs = [f"{n} {c}" for n, c in zip(names, "ABCDEFGHJKLM")]
entry = {r: R.choice(["A7", "B3", "C4", "D5"]) for r in regs}
VOCAB = ("antenna radio repeater weather morning evening signal battery solar panel hill canal church mast car handheld firmware "
         "update club meeting net tonight tomorrow yesterday walk bike train coffee lunch dinner garden dog rain wind sun cold warm "
         "range test node map route hop packet channel message reply heard loud clear weak strong new old fixed broken charger").split()
def chat(): return " ".join(R.choice(VOCAB) for _ in range(R.randint(5, 10))).capitalize() + R.choice(["?", ".", "!", ""])
OPEN = ["Hey all,", "Hello mesh,", "Quick one:", "FYI", "Heads up,", "Good news,", "Anyone want"]
BODY = ["free signal boost for your node", "boost your node signal for free", "get a free boost on your repeater", "your node can have a free signal boost",
        "signal boost, free, for any node", "free boost for nodes, no catch"]
TAIL = ["join at boost-node example dot com", "details: boost-node example dot com", "see boost-node example dot com", "boost-node example dot com has the sign up"]
def spam(): return f"{R.choice(OPEN)} {R.choice(BODY)}, {R.choice(TAIL)}"
def fresh(): return "".join(R.choice(string.ascii_uppercase + string.digits) for _ in range(R.choice([6, 7, 8]))) if R.random() < 0.5 else R.choice(["Bob", "Tim", "Sam", "Liz", "Ann", "Dan"]) + str(R.randint(10, 99))
STEP = 300
def tick(stats, attack):
    for r in regs:
        if R.random() < STEP / 5400:
            raw, path = f"{r}: {chat()}", [entry[r], "2F"]
            stats["reg_sent"] += 1; stats["reg_held"] += decide(raw, path) == "drop"; add(raw, path)
    if attack and R.random() < STEP / 2700:
        raw = f"{fresh()}: {spam()}"; path = [R.choice(["6A", "9C", "B1", "E4"])] + [R.choice(["%02X" % i for i in range(256)]) for _ in range(R.randint(2, 6))] + ["2F"]
        h = decide(raw, path) == "drop"; stats["spam_sent"] += 1; stats["spam_held"] += h; stats["hours"][min(71, int((CLOCK[0] - T0) // 3600))][0 if h else 1] += 1; add(raw, path)
    g.poll_once(); CLOCK[0] += STEP
T0 = CLOCK[0]
warm = {"reg_sent": 0, "reg_held": 0, "spam_sent": 0, "spam_held": 0, "hours": [[0, 0] for _ in range(24)]}
for _ in range(6 * 12): tick(warm, False)
g.apply_settings({"mode": "protect"})
T0 = CLOCK[0]
S = {"reg_sent": 0, "reg_held": 0, "spam_sent": 0, "spam_held": 0, "hours": [[0, 0] for _ in range(72)]}
for h in range(72):
    quiet = 14 <= h < 24 or 38 <= h < 48
    for _ in range(12): tick(S, not quiet)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
days = [[sum(S["hours"][d * 24 + x][0] for x in range(24)), sum(S["hours"][d * 24 + x][1] for x in range(24))] for d in range(3)]
print("per day (stopped/let through):", [f"{a}/{b}" for a, b in days])
print(f"regulars held {S['reg_held']}/{S['reg_sent']}, drip stopped {S['spam_held']}/{S['spam_sent']}")
check(S["spam_sent"] >= 40 and S["reg_sent"] >= 40, "the scenario really sent both: %s/%s" % (S["spam_sent"], S["reg_sent"]))
check(100 * S["reg_held"] / max(S["reg_sent"], 1) <= 3, "regulars held 3 percent or less: %s/%s" % (S["reg_held"], S["reg_sent"]))
check(sum(days[2]) >= 10 and days[2][0] / sum(days[2]) >= 0.5, "after two quiet spells the last day still stops at least half: %s of %s" % (days[2][0], sum(days[2])))
print(f"{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
