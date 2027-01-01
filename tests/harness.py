import json, threading, time, hashlib, hmac, random, string, sys, os
import tempfile
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPENHOP = os.environ.get("OPENHOP_SRC", os.path.join(REPO, "tests", ".openhop"))
TMP = tempfile.mkdtemp(prefix="sgtest-")
OPENHOP_CORE = os.environ.get("OPENHOP_CORE_SRC", os.path.join(REPO, "tests", ".openhop_core", "src"))
sys.path.insert(0, REPO); sys.path.insert(0, OPENHOP); sys.path.insert(0, OPENHOP_CORE)
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from Crypto.Cipher import AES
import spamguard as sg
from repeater.policy_engine import PolicyEngine
logging=__import__("logging"); logging.basicConfig(level=logging.ERROR)

def clear_of_midnight(margin=120):
    """Many tests count in whole days, so a test that straddles 00:00 UTC can see one day too many or too few. Wait the
    short time until the clock is clear of the boundary before any test starts (up to about four minutes, once a day)."""
    while time.time() % 86400 < margin or 86400 - time.time() % 86400 < margin:
        time.sleep(5)
clear_of_midnight()

def enc(sender, text, key=sg.PUBLIC_CHANNEL_KEY, sent=None, flags=0, raw=None):
    """A channel message as a radio would send it. raw (bytes) replaces "sender: text" for odd shapes."""
    k = sg._secret32(key)
    pt = int(time.time() if sent is None else sent).to_bytes(4,"little") + bytes([flags]) + (raw if raw is not None else f"{sender}: {text}".encode())
    pt += b"\x00" * ((-len(pt)) % 16)
    ct = AES.new(k[:16], AES.MODE_ECB).encrypt(pt)
    return (bytes([sg.channel_hash_byte(key)]) + hmac.new(k, ct, hashlib.sha256).digest()[:2] + ct).hex()

class Mock:
    def __init__(self, port):
        self.packets=[]; self.policy={"policy_engine":{"enabled":True,"default_action":"allow","rules":[
            {"id":1,"name":"my own rule","enabled":True,"if":{"field":"hop_count","op":"equals","value":99},"then":{"action":"drop"}}],"objects":{}},"groups":{}}
        self.posts=0; self.links=None; m=self; self.filtered=True; self.filtered_calls=0; self.recent_calls=0; self.plugins=None  # optional handler for openHop's /api/plugins endpoints
        class H(BaseHTTPRequestHandler):
            def log_message(self,*a): pass
            def do_GET(self):
                from urllib.parse import urlparse, parse_qs
                u=urlparse(self.path); q={k:v[0] for k,v in parse_qs(u.query).items()}
                if u.path.startswith("/api/plugins"):
                    if not m.plugins: self.send_response(404); self.end_headers(); return
                    return m.plugins(self, "GET", u.path, q)
                if "filtered_packets" in u.path:
                    if not m.filtered:
                        self.send_response(404); self.end_headers(); return
                    m.filtered_calls+=1; m.last_q=q
                    if getattr(m,"filtered_fail",None) and m.filtered_fail(q):   # a test can make some requests fail
                        self.send_response(500); self.end_headers(); return
                    tsn=lambda p: p["timestamp"] if isinstance(p.get("timestamp"),(int,float)) and not isinstance(p.get("timestamp"),bool) else 0.0   # a malformed row has no usable time
                    rows=[p for p in m.packets if ("type" not in q or p["type"]==int(q["type"]))
                          and ("start_timestamp" not in q or tsn(p)>=float(q["start_timestamp"]))
                          and ("end_timestamp" not in q or tsn(p)<=float(q["end_timestamp"]))]
                    rows=sorted(rows,key=lambda p:-tsn(p))[:int(q.get("limit",1000))]
                    d={"success":True,"data":rows}
                elif "neighbor_links" in u.path:
                    d={"success":True,"data":{"links":m.links,"count":len(m.links)}} if m.links is not None else {"success":False}
                elif u.path=="/api/stats" and getattr(m,"oh_mode",None):
                    d={"success":True,"data":{"config":{"repeater":{"mode":m.oh_mode}}}}
                elif "recent_packets" in u.path:
                    m.recent_calls+=1
                    d={"success":True,"data":sorted(m.packets,key=lambda p:-p["timestamp"])[:int(q.get("limit",100))]}
                else:
                    d={"success":True,"data":m.policy}
                b=json.dumps(d).encode(); self.send_response(200); self.end_headers(); self.wfile.write(b)
            def do_POST(self):
                if self.path.startswith("/api/trace"):
                    body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                    m.traces=getattr(m,"traces",[])+[body]
                    if not getattr(m,"trace",None): self.send_response(404); self.end_headers(); return
                    b=json.dumps(m.trace(body)).encode(); self.send_response(200); self.end_headers(); self.wfile.write(b); return
                if self.path.startswith("/api/plugins"):
                    if not m.plugins: self.send_response(404); self.end_headers(); return
                    return m.plugins(self, "POST", self.path.split("?")[0], {})
                body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                pe=body["policy_engine"]; objs=pe["objects"]=dict(pe.get("objects") or {})
                # openHop builds these two from its own Groups page at every save (1.1.2 to 1.1.6), whatever was sent
                gs=m.policy.get("groups") or {}; ids=lambda k: {x["id"]:[e["value"] for e in x.get("entries",[])] for x in gs.get(k,[])}
                objs["channel_hash_groups"]=ids("channel_hashes"); objs["pubkey_groups"]=ids("pubkeys")
                m.policy["policy_engine"]=pe; m.posts+=1
                self.send_response(200); self.end_headers(); self.wfile.write(b'{"success":true}')
        self.srv=ThreadingHTTPServer(("127.0.0.1",port),H); threading.Thread(target=self.srv.serve_forever,daemon=True).start()
    def add(self, sender, text, path, ago=0, key=sg.PUBLIC_CHANNEL_KEY, rssi=None):
        self.packets.append({"id":len(self.packets)+1,"timestamp":time.time()-ago,"type":5,"payload":enc(sender,text,key),
            "packet_hash":os.urandom(8).hex(),"original_path":json.dumps(path),**({"rssi":rssi,"snr":6.0} if rssi is not None else {})})
    def decide(self, sender, text, path, key=sg.PUBLIC_CHANNEL_KEY):
        class P:
            def __init__(s): s.payload=bytearray(bytes.fromhex(enc(sender,text,key))); s.transport_codes=[0,0]
            def get_path_hashes_hex(s): return path
            def get_payload_type(s): return 5
            def get_payload(s): return s.payload
        return PolicyEngine(self.policy["policy_engine"]).evaluate(P(),{"payload_type":5,"hop_count":len(path)}).action

PORT=[18100]
def guard(m, **over):
    st=os.path.join(TMP, f"state_{PORT[0]}.json")
    for x in (st, st+".bak", st+".gz", st+".gz.bak"):
        if os.path.exists(x): os.remove(x)
    # Most tests were written when one message made a name "known"; they test other things, so keep that.
    cfg={"openhop_url":f"http://127.0.0.1:{m.srv.server_address[1]}","api_key":"t","mode":"protect","state_file":st,
         "known_min_msgs":1,"known_min_minutes":0,"vary_limits":False,
         # The standing symbol-junk block (6.29.0) is tested on its own in testsymboljunk.py; older tests
         # count blocks and Activity lines from scratch, so it stays off unless a test turns it on.
         "symbol_junk":False,
         # On by default from 6.32.0; older tests describe them switched on one at a time (testmigrated632.py
         # checks the new defaults), so the harness starts with them as they were.
         "public_bots":False, "public_bots_log_only":True, "quick_resend_hold":False,
         # On (and holding) by default from 6.41.0; testtextsense.py checks the new default.
         "text_sense":False, "text_sense_log_only":True,
         # On by default from 6.58.0; testrelease658.py checks the new defaults.
         "punct_names":False, "newcomer_quiet":False, "renew_holds":False}
    verify=over.pop("verify_adverts", False)   # tests build adverts without a real signature unless they ask for the check
    cfg.update(over); g=sg.SpamGuard(cfg); g.VERIFY_ADVERTS=verify; return g
def mock():
    PORT[0]+=1; return Mock(0)
def rname(n=8, lower=False):
    # A made-up name in the style the spammer uses. Re-rolled on the rare chance it comes out looking
    # like a device's default name (all hex), which SpamGuard deliberately counts for less.
    while True:
        s="".join(random.choice(string.ascii_uppercase+string.digits) for _ in range(n-1))+random.choice(string.digits)
        if not (n == 8 and all(c in "0123456789ABCDEF" for c in s)):
            return s.lower() if lower else s
RESULTS=[]
def check(name, cond, detail=""):
    RESULTS.append((name,bool(cond))); print(("PASS " if cond else "FAIL ")+name+(("  -- "+str(detail)) if detail and not cond else ""))


def read_state(path):
    """The saved state, whichever form SpamGuard wrote it in (compressed from 6.51)."""
    for p in sg.state_candidates(path):
        if os.path.exists(p):
            return sg.read_state_file(p)
    raise FileNotFoundError(path)


def save_now(g, wait=30):
    """A forced save that is on the disk when this returns. SpamGuard puts a save off while the card is still busy
    with the last one, so on a slow machine a plain forced save may not have been written yet."""
    for again in (True, False):
        th = getattr(g, "_save_thread", None)
        if th is not None: th.join(wait)
        if again: g._save_state(force=True)


def write_state(path, st):
    """Put a state file where SpamGuard will read it first (compressed, as 6.51 writes it)."""
    import gzip as _gz
    with open(path + ".gz", "wb") as f:
        f.write(_gz.compress(json.dumps(st).encode()))
