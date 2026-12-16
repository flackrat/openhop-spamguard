# Experimental: time-outs for spammers and their other names, and clear-cut held messages answered automatically.
# All names and messages are made up.
import sys, logging
from harness import *
logging.disable(logging.WARNING)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)

def E(name, text, ago=600):
    return sg.Event(time.time()-ago, ["A1","B2"], name, text, "Public")
SPAM="Quarry giveaway tonight, free gravel for everyone at the yard"
check(sg.DEFAULT_CONFIG["auto_timeout"] is False and sg.DEFAULT_CONFIG["auto_review"] is False, "both off by default")

m=mock(); g=guard(m, auto_timeout=True); g.apply_settings({"mode":"protect"}); g.poll_once()
g.spam_marked["Quarry Spam"]=[time.time()-600]
for n in ("Quarry Spam","Quarry Alt1","Quarry Alt2"): g.events.append(E(n, SPAM))
g.events.append(E("Quarry Ann", "good morning all")); g.events.append(E("Quarry Spam", "good morning all"))   # greetings never tie names together
g.events.append(E("Quarry Bob", "morning all, anyone at the quarry later?"))
cand=g.timeout_candidates(time.time())
check(set(cand)=={"Quarry Spam","Quarry Alt1","Quarry Alt2"}, "the marked name and new names with the same message are picked")
check("same message" in cand["Quarry Alt1"][1], "the reason says why")
g.last_sync=0; g.sync_pending=True; g.poll_once()
held={b["value"] for b in g.blocks.values() if b.get("source")=="timeout"}
check(held=={"Quarry Spam","Quarry Alt1","Quarry Alt2"}, "they are timed out")
check(all(b["expires"]-time.time()<=g.TIMEOUT_SECONDS+5 for b in g.blocks.values() if b.get("source")=="timeout"), "time-outs end by themselves")
# known people are never timed out
g2=guard(mock(), auto_timeout=True); g2.poll_once()
g2.spam_marked["Quarry Spam"]=[time.time()-600]
g2.events.append(E("Quarry Spam", SPAM)); g2.events.append(E("Quarry Known", SPAM))
g2.allow_senders.add("Quarry Known") if isinstance(g2.allow_senders,set) else g2.allow_senders.update({"Quarry Known":1})
check("Quarry Known" not in g2.timeout_candidates(time.time()), "a name on your allow list is never timed out")
# off
g3=guard(mock()); g3.apply_settings({"mode":"protect"}); g3.poll_once()
g3.spam_marked["Quarry Spam"]=[time.time()-600]; g3.events.append(E("Quarry Spam", SPAM)); g3.poll_once()
check(not any(b.get("source")=="timeout" for b in g3.blocks.values()), "nothing is timed out with the setting off")

# auto review
g4=guard(mock(), auto_review=True)
ag=g4._q_agrees_fn([{"sender":f"Quarry N{i}","text":SPAM} for i in range(3)]+[{"sender":"Quarry Solo","text":"a single odd message here"}])
check(ag({"sender":"Quarry N1","text":SPAM}), "the same message from three new names is clear-cut")
check(not ag({"sender":"Quarry Solo","text":"a single odd message here"}), "a lone new name still asks for an answer")
g4.spam_marked["Quarry Spam"]=[time.time()-600]; ag=g4._q_agrees_fn([])
check(ag({"sender":"Quarry Spam","text":"anything"}), "a name marked as spam today is clear-cut")
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
