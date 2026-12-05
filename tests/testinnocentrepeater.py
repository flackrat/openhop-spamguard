# Innocent-repeater regression (6.65.1). The map names a repeater only when the evidence supports it, and an innocent
# repeater is never blamed for being the convenient match. Six rules, each checked on the real code with made-up keys:
#   1 two repeaters with one name and different keys stay separate identities
#   2 a shared one-byte code never makes an attribution unique
#   3 an ambiguous entry names no source (no position, no key, no name)
#   4 later adverts and lost evidence never move an attribution toward confirmed
#   5 missing evidence (no position, no history) counts neither for nor against a repeater
#   6 location claims and attribution never change a block, a mark or any repeater's standing
# The map's pins and side panel for these states are checked in testambiguousmapui and testmaplayoutui.
import json, time, logging
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
now = time.time()
CODE = "AB"
KA = CODE + "1" * 62
KB = CODE + "2" * 62
KC = CODE + "3" * 62
RANK = {"unresolved": 0, "ambiguous": 1, "probable": 2, "confirmed": 3}

def world(keys, next_to=(), names=None, first=None, listed=True):
    """A repeater that has heard these repeaters (all sharing the code); next_to are the ones seen next to the repeater after them."""
    g = guard(mock())
    for k in keys:
        g.node_ids[k] = now - 100
        g.node_first[k] = (first or {}).get(k, now - 30 * 86400)
    if listed:
        g.repeaters = {"ts": now, "list": [{"key": k, "name": (names or {}).get(k, "Hill"), "lat": 40.0, "lon": -96.0, "seen": now - 100} for k in keys]}
    nb = {k: {"ZZ"} for k in next_to}
    g.adv_neighbours = lambda: {"nb": nb, "pairs": set()}
    return g

def attr(g, key=KA, seconds=("ZZ",)):
    e = {"code": CODE, "kind": "id", "exact": 5, "d7": 5, "first": now - 5 * 86400, "last": now - 3600, "key": key,
         "shared": g.code_share(CODE, key)}
    return g.attribution(e, list(seconds))

# 1. one name, two keys: separate everywhere
g = world([KA, KB], next_to=[KA])
cc = g.code_check(CODE, ["ZZ"])
names = [c["name"] for c in cc["cands"]]
check(names == ["Hill", "Hill"], f"two repeaters with one name are both listed: {names}")
check(len({c["tail"] for c in cc["cands"]}) == 2, "and told apart by their key endings")
nx = {c["tail"]: c["next"] for c in cc["cands"]}
check(sorted(nx.values()) == [False, True] and nx[KA[-6:].upper()] is True, f"only the one with this key was seen next to the second repeater: {nx}")
g.pos_hist[KA] = [[now - 400 * 86400, 39.0, -96.8], [now - 3 * 86400, 40.2, -96.8]]
check(g.location_note(KA, now) and g.location_note(KB, now) is None, "a location history belongs to one key, not to everything with that name")

# 2. a shared code is never unique, whatever the evidence
for nxt in ([], [KA], [KA, KB]):
    g = world([KA, KB], next_to=nxt)
    a = attr(g)
    check(a["state"] != "confirmed", f"two repeaters share the code, next to {len(nxt)} of them: {a['state']}, never confirmed")
g = world([KA, KB], next_to=[KA, KB])
check(attr(g)["state"] == "ambiguous", "the route cannot tell them apart: ambiguous")
check(attr(world([KA, KB], next_to=[KA]))["state"] == "probable", "one of them seen next to the route: probable, not confirmed")

# 3. an ambiguous entry names no source
a = attr(world([KA, KB], next_to=[KA, KB]))
check(a["state"] == "ambiguous" and not ({"lat", "lon", "key", "name"} & set(a)), f"ambiguous: no position, key or name on the entry itself: {sorted(a)}")
check(KA not in json.dumps(a) and KB not in json.dumps(a), "and no full key anywhere in it")

# 4. later adverts and lost evidence never raise an attribution
g1 = world([KA], next_to=[KA])
s1 = attr(g1)["state"]
g2 = world([KA, KB], next_to=[KA], first={KB: now - 60})   # a second repeater with the code is heard after the incident
s2 = attr(g2)["state"]
g3 = world([KA, KB], next_to=[KA, KB], first={KB: now - 60})   # and it turns out to be next to the route too
s3 = attr(g3)["state"]
g4 = world([KA, KB], next_to=[], first={KB: now - 60})   # the supporting adverts are gone
s4 = attr(g4)["state"]
g5 = world([], next_to=[], listed=False)
g5.repeaters = {"ts": now, "list": []}   # every candidate disappears
s5 = attr(g5)["state"]
seq = [s1, s2, s3, s4, s5]
check(seq == ["confirmed", "probable", "ambiguous", "unresolved", "unresolved"], f"each conflicting or lost piece of evidence lowers it or leaves it: {seq}")
check(all(RANK[b] <= RANK[a] for a, b in zip(seq, seq[1:])), "never raised by evidence that conflicts or goes missing")
check(attr(g5, seconds=())["state"] in ("unresolved",), "unknown stays unknown on a one-repeater route too")
check(attr(g5, seconds=("ZZ", "YY"))["state"] == "unresolved", "and with several repeaters after it")
g3.cfg["route_narrowing"] = True
a = attr(g3)
late = {c["name"] + c["tail"]: c["late"] for c in a.get("cands", [])}
check(a["state"] == "ambiguous" and any(late.values()) and not all(late.values()), f"a repeater first heard after the spam is flagged, the state stays ambiguous: {late}")

# 5. missing evidence counts neither way
g = world([KA, KB], next_to=[KA, KB], first={KA: now - 30 * 86400})
del g.node_first[KB]   # no history at all for B
g.cfg["route_narrowing"] = True
a = attr(g)
bysig = {c["tail"]: c for c in a["cands"]}
cb, ca = bysig[KB[-6:].upper()], bysig[KA[-6:].upper()]
check(cb["late"] is False and cb["lat"] is not None or cb["late"] is False, "no history is not marked late (not held against it)")
check(("heard here before the spam" in ca["signs"]) and ("heard here before the spam" not in cb["signs"]), f"and not credited as heard before either: {ca['signs']} vs {cb['signs']}")
g.repeaters = {"ts": now + 1, "list": [{"key": KA, "name": "Hill", "seen": now}, {"key": KB, "name": "Hill", "seen": now}]}   # neither has a position
a = attr(g)
check(a["state"] == "ambiguous" and len(a["cands"]) == 2, "no position on either: still both listed as possibilities, neither dropped")

# 6. location and attribution never touch blocks, marks or standing
g = world([KA, KB], next_to=[KA, KB])
g.cfg["route_narrowing"] = True
g._add_block("hop:CD", "hop", "CD", "A first repeater", "spam", channel="Public", ttl=3600)
snap = lambda: json.dumps([g.blocks, g.known, getattr(g, "allow_senders", set()) and sorted(g.allow_senders), g.trust_on], sort_keys=True, default=str)
before = snap()
g.pos_hist[KA] = [[now - 400 * 86400, 39.0, -96.8], [now - 3 * 86400, 40.2, -96.8]]
g.pos_hist[KB] = [[now - 400 * 86400, 39.0, -96.8], [now - 30 * 86400, 40.2, -96.8]]
for k in (KA, KB):
    g.location_note(k, now)
    attr(g, key=k)
check(snap() == before, "blocks, known senders, answers and trust are exactly as they were after attribution and location notes")
check(not any(b["kind"] == "hop" and b.get("value") in (CODE, KA[:2]) for b in g.blocks.values()), "no hold was made on the shared code")

print(f"{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
