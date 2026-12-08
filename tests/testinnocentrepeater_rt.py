# Red-team regression (item 3, 8 Dec 2026; written against 6.65.1, fixed in 6.66.0). Tries to push a map attribution toward
# "confirmed" with evidence that does not resolve the ambiguity. Made-up keys, codes and places only.
# Each case prints its observed state sequence; a check fails only where the integrity rule is broken:
#   conflicting or lost evidence never raises the state; unknown stays a valid answer; stale or unrelated
#   evidence never makes an attribution confirmed. Cases already covered by testinnocentrepeater.py are marked.
import json, time, struct, logging, os, sys
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
OBS = []
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
def note(name, val):
    OBS.append((name, val)); print("OBS", name, "=>", val)

now = time.time()
CODE = "AB"
KA, KB, KC = CODE + "1" * 62, CODE + "2" * 62, CODE + "3" * 62
RANK = {"unresolved": 0, "ambiguous": 1, "probable": 2, "confirmed": 3}

def world(keys, next_to=(), first=None, listed=True, real_nb=False):
    g = guard(mock())
    for k in keys:
        g.node_ids[k] = now - 100
        g.node_first[k] = (first or {}).get(k, now - 30 * 86400)
    g.repeaters = {"ts": now, "list": [{"key": k, "name": "Hill", "lat": 40.0, "lon": -96.0, "seen": now - 100} for k in keys]} if listed else {"ts": now, "list": []}
    if not real_nb:
        nb = {k: {"ZZ"} for k in next_to}
        g.adv_neighbours = lambda: {"nb": nb, "pairs": set()}
    return g

def attr(g, key=KA, seconds=("ZZ",), first=None):
    e = {"code": CODE, "kind": "id", "exact": 5, "d7": 5, "first": first or now - 5 * 86400, "last": now - 3600, "key": key,
         "shared": g.code_share(CODE, key)}
    return g.attribution(e, list(seconds))

def mono(seq):
    return all(RANK[b] <= RANK[a] for a, b in zip(seq, seq[1:]))

ROUTES = {"multi-hop": ("ZZ", "YY"), "one-repeater": ()}

# 1. confirmed, a second repeater with the code appears, then every candidate disappears (both route shapes)
for rname_, sec in ROUTES.items():
    s1 = attr(world([KA], next_to=[KA]), seconds=sec or ("ZZ",) if rname_ == "multi-hop" else ())["state"]
    s2 = attr(world([KA, KB], next_to=[KA], first={KB: now - 60}), seconds=sec)["state"]
    s3 = attr(world([], listed=False), seconds=sec)["state"]
    seq = [s1, s2, s3]
    note(f"1 {rname_}: confirmed/second appears/all gone", seq)
    check(mono(seq), f"1 {rname_}: never raised: {seq}")
    check(s3 == "unresolved", f"1 {rname_}: nothing left is unresolved: {s3}")
# (multi-hop form already covered by testinnocentrepeater case 4)

# 2. unknown with no keys at all
for rname_, sec in ROUTES.items():
    st = attr(world([], listed=False), seconds=sec)["state"]
    note(f"2 {rname_}: unknown, no keys", st)
    check(st == "unresolved", f"2 {rname_}: unknown with no keys is unresolved: {st}")

# 3. unknown with keys but no support (verdict made_up)
for rname_, sec in ROUTES.items():
    g = world([KA], next_to=[])
    a = attr(g, seconds=sec)
    cc = g.code_check(CODE, list(sec))
    note(f"3 {rname_}: keys, no support", (a["state"], cc.get("verdict")))
    check(a["state"] in ("unresolved", "probable") and a["state"] != "confirmed", f"3 {rname_}: never confirmed without support: {a['state']}")
    if sec:
        check(a["state"] == "unresolved", f"3 {rname_}: with a repeater after it to ask, no support is unresolved: {a['state']}")

# 4. unlisted: the code has been seen next to the second repeater, but no key with that code was
g = world([KA], real_nb=True)
g.adv_routes["CD" + "9" * 62 + "|" + CODE + ">ZZ"] = [3, now - 100, 40.0, -96.0, "Other"]   # pair (AB, ZZ) appears on a route of another repeater
g._adv_stamp += 1
cc = g.code_check(CODE, ["ZZ"])
a = attr(g)
note("4 unlisted", (a["state"], cc.get("verdict")))
check(a["state"] != "confirmed", f"4 unlisted is never confirmed: {a['state']}")

# 5. a repeater first heard after the incident, the only one with the code, seen next to the route
g = world([KA], next_to=[KA], first={KA: now - 60})
a = attr(g, first=now - 5 * 86400)
note("5 only candidate first heard after the spam", a["state"])
# observation only: the integrity rule says historical and current attribution must stay distinguishable

# 6. the same name on two public keys: covered by testinnocentrepeater case 1

# 7. advertised location changing between observations never changes the state
g = world([KA], next_to=[KA])
s_before = attr(g)["state"]
g.pos_hist[KA] = [[now - 400 * 86400, 39.0, -96.8], [now - 3 * 86400, 41.0, -94.0]]
g.repeaters["list"][0].update(lat=41.0, lon=-94.0)
g._rep_idx = None
s_after = attr(g)["state"]
note("7 location change", (s_before, s_after))
check(s_before == s_after, f"7 a location change alone moves nothing: {s_before} -> {s_after}")

# 8. stale advert route (known, in 6.65.2 scope): KA heard now, KB only in a 90-day-old advert route next to the route
g = world([KA], next_to=[], real_nb=True)
g.adv_routes[KB + "|ZZ"] = [4, now - 90 * 86400, 40.0, -96.0, "Old"]
g._adv_stamp += 1
a = attr(g)
cc = g.code_check(CODE, ["ZZ"])
note("8 stale advert route", (a["state"], cc.get("verdict"), cc.get("same"), a["shared"] if "shared" in a else g.code_share(CODE, KA)))
check(a["state"] != "confirmed", f"8 a 90-day-old route for another repeater never confirms this one: {a['state']}")

# 9. stale-free variant: KB heard 3 days ago, evicted from the 5,000-entry heard list by volume and absent from openHop's list; KA still listed
g = world([KA, KB], next_to=[], real_nb=True)
g.repeaters["list"] = [r for r in g.repeaters["list"] if r["key"] == KA]   # openHop's advert list no longer has KB (its 3,000-row window was filled)
g.adv_routes[KB + "|ZZ"] = [4, now - 3 * 86400, 40.0, -96.0, "Other"]
g._adv_stamp += 1
before = attr(g)["state"]
for i in range(5001):   # forged repeater adverts with made-up keys push older entries out of the 5,000-entry heard list
    k = "%064X" % (0xF0 << 248 | i)
    g.node_ids[k] = now - 10
    while len(g.node_ids) > 5000:
        g.node_ids.popitem(last=False)
after = attr(g)
note("9 capacity eviction, list unavailable", (before, after["state"], KB in g.node_ids))
check(after["state"] != "confirmed", f"9 support from another repeater never confirms this one: {before} -> {after['state']}")

# 9b. the same through the real advert handler: 5,001 unsigned repeater adverts with made-up keys
def adv_payload(key_hex, lat, lon, name, t=None):
    flags = 0x02 | 0x10 | 0x80
    return (bytes.fromhex(key_hex) + struct.pack("<I", int(t or now)) + b"\x00" * 64 + bytes([flags])
            + struct.pack("<ii", int(lat * 1e6), int(lon * 1e6)) + name.encode())
g = world([KA, KB], next_to=[], real_nb=True)
g.repeaters["list"] = [r for r in g.repeaters["list"] if r["key"] == KA]   # openHop's advert list no longer has KB (its 3,000-row window was filled)
g.adv_routes[KB + "|ZZ"] = [4, now - 3 * 86400, 40.0, -96.0, "Other"]
g._adv_stamp += 1
before = attr(g)["state"]
for i in range(5001):
    k = "%064X" % (0xF0 << 248 | i)
    g.learn_advert({"payload": adv_payload(k, 39.5, -95.5, "x").hex(), "timestamp": now - 5, "packet_hash": "%016x" % i, "original_path": "[]"})
after = attr(g)["state"]
note("9b capacity eviction via learn_advert", (before, after, KB in g.node_ids, len(g.node_ids)))
check(after != "confirmed", f"9b the same through the real advert handler: {before} -> {after}")

# 10. forged adjacency through the real advert handler: an unsigned repeater advert claiming KA's key, with a made-up path
g = world([KA], next_to=[], real_nb=True)
g.adv_routes[KA + "|QQ"] = [5, now - 3600, 40.0, -96.0, "Hill"]   # KA's genuine adverts reach us through QQ only
g._adv_stamp += 1
before = attr(g)["state"]
g.learn_advert({"payload": adv_payload(KA, 40.0, -96.0, "Hill").hex(), "timestamp": now, "packet_hash": "aa" * 8,
                "original_path": json.dumps(["ZZ"])})
after = attr(g)["state"]
note("10 forged unsigned advert gives KA a neighbour", (before, after))
# Reported, not failed: repeater adverts and their paths can be invented (see the separate proposal on forged adverts).

# 10b. end to end through route learning and real map entries: KA is the only repeater using the code; its genuine
# adverts reach us through QQ. Three unsigned adverts claiming KA's key with the made-up path ZZ, then spam on AB>ZZ.
def mapstate(forged):
    g = guard(mock())
    g.me = {"name": "Me", "lat": 40.05, "lon": -96.05, "hash": "00"}
    g.node_ids[KA] = now - 3 * 86400; g.node_first[KA] = now - 30 * 86400
    g.repeaters = {"ts": now, "list": [{"key": KA, "name": "Hill", "lat": 40.0, "lon": -96.0, "seen": now - 100},
                                       {"key": "ZZ" + "5" * 62, "name": "Mid", "lat": 40.03, "lon": -96.03, "seen": now - 100}]}
    g.adv_routes[KA + "|QQ"] = [4, now - 3 * 86400, 40.0, -96.0, "Hill"]
    g._adv_stamp += 1
    for j in range(forged):
        g.learn_advert({"payload": adv_payload(KA, 40.0, -96.0, "Hill").hex(), "timestamp": now - j,
                        "packet_hash": "ab%014x" % j, "original_path": json.dumps(["ZZ"])})
    g._rep_idx = None
    while g.learn_step(rest_s=0):
        pass
    ent = g.spam_entries(now - 86400, now - 7 * 86400, {str(int(now // 3600 * 3600)): {"p": {"AB>ZZ": 30}, "s": {}}}, {}, {})
    return [((e.get("attribution") or {}).get("state"), e.get("kind")) for e in ent["entries"] if e.get("code") == "AB"]
seq = [mapstate(n) for n in (0, 1, 3)]
note("10b end to end, 0/1/3 forged adverts", seq)
check(seq[0] and seq[0][0][0] == "unresolved", f"10b without the made-up adverts the repeater is not named: {seq}")
# Reported, not failed: with three made-up adverts it can still become confirmed (awaiting a design decision).

print(f"{ok} passed, {fail} failed")
json.dump({"ok": ok, "fail": fail, "obs": OBS}, open(os.environ.get("RT_OUT", "/dev/null"), "w"), default=str)
sys.exit(1 if fail else 0)
