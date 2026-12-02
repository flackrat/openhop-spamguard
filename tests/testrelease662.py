# 6.62.0: more look-alike characters are folded, and short messages from one name that repeat with a small change
# are counted as repeats. Made-up names and text only.
import time, logging
from harness import *
logging.disable(logging.CRITICAL)
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)

plain="Quarry Walker says the slate yard is closed and nobody should drive up there today"
check(sg.VERSION=="6.62.0","version %s"%sg.VERSION)

# --- raised digits, small capitals and symbol look-alikes fold to the plain message
for v,why in (("¹Quarry Walker says the ²slate yard is closed and nobody should drive up there today","raised digits"),
              ("Qᴜᴀʀʀʏ Walker says the slate yard is closed and nobody should drive up there today","small capitals"),
              ("Quarry Walker says the sl∆te yard is closed and nobody should drive up there today","symbol for a letter")):
    check(sg.normalise(v)==sg.normalise(plain),"%s: %r"%(why,sg.normalise(v)))

# --- ordinary text with these characters is only lightly touched
check(sg.normalise("tower is 3m² tall")==sg.normalise("tower is 3m tall"),"a raised digit is dropped, nothing else changes")
check(sg.normalise("Quarry Walker, 73 all")==sg.normalise("quarry walker 73 all"),"plain text unchanged")

# --- a short greeting from one name with one changing word is now a repeat (seven words)
m=mock(); g=guard(m,floodguard=False,known_min_msgs=3,known_min_minutes=60); g.apply_settings({"mode":"protect"}); g.last_sync=0; g.sync_pending=True; g.poll_once()
words=["Pixel","Sausage","Wren","Biscuit","Kestrel","Nomad","Pylon","Ferret"]
stopped=0
for i,w in enumerate(words*3):
    line="Hello %s%d, welcome aboard! from Slate Yard Relay"%(w,i)
    t=time.time()-7000+i*250
    stopped+=m.decide("Quincy Slate",line,["C1","D2"])=="drop"
    m.packets.append({"id":len(m.packets)+1,"timestamp":t,"type":5,"payload":enc("Quincy Slate",line,sent=t),"packet_hash":os.urandom(8).hex(),"original_path":json.dumps(["C1","D2"])})
    g.last_sync=0; g.sync_pending=True; g.poll_once()
check(stopped>=10,"the short template is stopped most of the time: %d of 24"%stopped)

# --- ordinary chat from a regular is not held by it
m2=mock(); g2=guard(m2,floodguard=False,known_min_msgs=3,known_min_minutes=60); g2.apply_settings({"mode":"protect"}); g2.last_sync=0; g2.sync_pending=True; g2.poll_once()
held=0
chat=["morning all from the hill","anyone about on the north side","signal report please from the valley","thanks for the relay earlier","back home now 73 all","is the slate yard repeater up today"]
for i in range(18):
    t=time.time()-6000+i*300
    line=chat[i%len(chat)]+" %d"%i
    held+=m2.decide("Quarry Moor",line,["4C","D2"])=="drop"
    m2.packets.append({"id":len(m2.packets)+1,"timestamp":t,"type":5,"payload":enc("Quarry Moor",line,sent=t),"packet_hash":os.urandom(8).hex(),"original_path":json.dumps(["4C","D2"])})
    g2.last_sync=0; g2.sync_pending=True; g2.poll_once()
check(held==0,"ordinary chat is not held: %d"%held)

print("testrelease662: %d ok, %d failed"%(ok,fail))
sys.exit(1 if fail else 0)
