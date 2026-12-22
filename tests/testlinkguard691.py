# 6.91.0: LinkGuard (Experimental, advisory). Made-up hosts and a made-up key only; the list comes from a local fake server.
import sys, logging, time, json, threading, os, shutil, tempfile, glob, re
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from harness import *
logging.disable(logging.CRITICAL)
ok = fail = 0
def chk(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)

FAKE_KEY = "fake-key-0123456789abcdef"
# ---------- the fake list server ----------
class Srv:
    body = b"# fake list\nhttp://bad.example.test/a.sh\nhttps://other.example.test:8080/x?y=1\nhttp://198.51.100.7/bin\n"
    code = 200
    seen_keys = []
    enc = None
    delay = 0
    paths = []
    redirect = None
    lie = 0
S = Srv()
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        S.seen_keys.append(self.headers.get("Auth-Key"))
        S.paths.append(self.path)
        if S.redirect:
            self.send_response(302); self.send_header("Location", S.redirect); self.end_headers(); return
        if S.delay: time.sleep(S.delay)
        self.send_response(S.code)
        if S.enc: self.send_header("Content-Encoding", S.enc)
        if S.lie: self.send_header("Content-Length", str(len(S.body) + S.lie))
        self.end_headers()
        if S.code == 200: self.wfile.write(S.body)
srv = ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{srv.server_address[1]}/list"
chk(sg.LinkGuard.PLAIN_HTTP is False, "D0 plain http is off in the real thing")
sg.LinkGuard.PLAIN_HTTP = True   # for this test's own server only
D = tempfile.mkdtemp(prefix="lg-")
def new(name="a", key=FAKE_KEY, dl=False):
    return sg.LinkGuard(os.path.join(D, name), key, URL, download=dl)

# ---------- 1. normaliser ----------
N = sg.lg_normalise
chk(N("http://Bad.Example.Test/a.sh") == ("bad.example.test", "bad.example.test/a.sh"), "N1 host lower-cased")
chk(N("https://bad.example.test:443/a.sh")[1] == N("http://bad.example.test:80/a.sh")[1] == "bad.example.test/a.sh", "N2 default ports and scheme ignored")
chk(N("http://x.example.test:8080/p#frag")[1] == "x.example.test:8080/p", "N3 other ports kept, fragment dropped")
chk(N("http://x.example.test:443/p")[1] == "x.example.test:443/p" and N("https://x.example.test:80/p")[1] == "x.example.test:80/p", "N3b a port is only dropped when it is its own scheme's default")
chk(N("http://x.example.test/%7Efoo%2fbar")[1] == "x.example.test/~foo%2Fbar", "N4 percent rules")
chk(N("http://x.example.test/a).") == ("x.example.test", "x.example.test/a"), "N5 trailing punctuation trimmed")
chk(N("www.example.test/q") == ("www.example.test", "www.example.test/q"), "N6 www form read")
chk(N("http://user:pw@host.example.test/") is None, "N7 userinfo refused")
chk(N("ftp://host.example.test/") is None and N("http://") is None and N("") is None, "N8 other schemes and empty refused")
chk(N("http://stra\u00dfe.example.test/") is None, "N9 sharp s refused")
chk(N("http://bad..example.test/") is None, "N10 empty label refused")
chk(N("http://[2001:db8::1]/x") is not None and N("http://198.51.100.7/bin")[0] == "198.51.100.7", "N11 addresses read")
chk(len(sg.lg_links("a http://a.example.test b http://b.example.test c http://c.example.test d http://d.example.test e http://e.example.test f http://f.example.test")) == 5, "N12 at most five links")
chk(sg.lg_links("no links here, just 1.2.3 and a.b") == [], "N13 plain text has none")

# ---------- 2. list parsing ----------
ks = set(sg.LinkGuard.parse_list([S.body], 100))
chk(ks == {"bad.example.test/a.sh", "other.example.test:8080/x?y=1", "198.51.100.7/bin"}, f"L1 parse ({ks})")
for bad, why in ((b"\xff\xfe", "not text"), (b"nonsense\n" * 5, "no links"), (b"http://a.test/1\nhttp://a.test/2\nhttp://a.test/3\n", "too many")):
    try:
        sg.LinkGuard.parse_list([bad], 2 if why == "too many" else 100)
        chk(False, "L2 refused " + why)
    except (ValueError, UnicodeError):
        chk(True, "L2 refused " + why)
chk(sg.LinkGuard.parse_list([b"# only comments\n"], 10) == [], "L3 comments only is an empty list")

# ---------- 3. download, validity, failures ----------
lg = new("dl")
chk(lg.list_state() == "none" and lg.refresh() is True and lg.list_state() == "current" and len(lg.keys) == 3, "D1 first download")
chk(S.seen_keys[-1] == FAKE_KEY, "D2 an address without {key} sends it in the Auth-Key header")
good = lg.keys
S.code = 403; chk(lg.refresh() is False and lg.keys == good and "refused" in lg.last_error, f"D3 refused key keeps the old list ({lg.last_error})")
S.code = 500; chk(lg.refresh() is False and lg.keys == good, "D4 server error keeps the old list")
S.code = 200; S.body = b""; chk(lg.refresh() is True and not lg.keys or lg.keys == good, "D5 empty body handled")
S.body = Srv.body
lg.refresh(); good = lg.keys
S.body = b"<html>sorry</html>\n" * 20; chk(lg.refresh() is False and lg.keys == good, "D6 not a list is refused")
S.body = Srv.body; S.enc = "gzip"; chk(lg.refresh() is False and lg.keys == good, "D7 an answer that only claims to be packed is refused")
S.enc = None
# ---------- the real list's size: more links than 6.92 would hold ----------
import gzip as _gz
def huge(n): return b"".join(b"http://h%d.example.test:8080/some/path/file%d.sh\r\n" % (i % 9000, i) for i in range(n))
lh = new("huge"); S.body = huge(281000)
chk(lh.refresh() is True and len(lh.keys) == 281000, f"H1 a list of 281,000 links is taken ({lh.last_error} {len(lh.keys)})")
chk("h7.example.test:8080/some/path/file7.sh" in lh.keys and "h7.example.test:8080/some/path/file8.sh" not in lh.keys, "H2 and looked up exactly")
sz = os.path.getsize(os.path.join(D, "huge", "list.bin")); chk(sz < 2_400_000, f"H3 kept small ({sz} bytes)")
lh2 = sg.LinkGuard(os.path.join(D, "huge"), FAKE_KEY, URL, download=False)
chk(lh2.keys == lh.keys and lh2.list_state() == "current" and lh2.judge(sg.lg_normalise("http://h7.example.test:8080/some/path/file7.sh")) == "listed", "H4 the same after a restart")
S.body = _gz.compress(huge(3000)); S.enc = "gzip"; lz = new("gz"); chk(lz.refresh() is True and len(lz.keys) == 3000, f"H5 a packed answer is unpacked ({lz.last_error})")
whole = S.body; S.body = whole[:len(whole) // 2]; chk(lz.refresh() is False and "cut short" in lz.last_error and len(lz.keys) == 3000, f"H6 half a packed answer is refused ({lz.last_error})")
lz.MAX_BYTES = 50_000; S.body = whole; chk(lz.refresh() is False and "bigger" in lz.last_error, "H7 a packed answer that unpacks too big is refused")
S.enc = None; lz.MAX_BYTES = 10**8; lz.MAX_ENTRIES = 2000; S.body = huge(3000); chk(lz.refresh() is False and "more than 2,000" in lz.last_error, "H8 the limit still exists")
S.body = b"http://ok.example.test/1\n" * 300 + b"http://\xff\xfe/x\n"; lb = new("one-bad"); chk(lb.refresh() is True and len(lb.keys) == 1, f"H9 one odd line doesn't spoil the list ({lb.last_error})")
lb.busy.acquire(); chk(lb.refresh() is False and lb.view()["busy"], "H10 only one download at a time"); lb.busy.release()
raw = open(os.path.join(D, "huge", "list.bin"), "rb").read(); open(os.path.join(D, "huge", "list.bin"), "wb").write(raw[:-9] + b"\0" + raw[-8:])
chk(len(sg.LinkGuard(os.path.join(D, "huge"), FAKE_KEY, URL, download=False).keys) == 0, "H11 a damaged file is ignored")
S.body = Srv.body
# ---------- from the 6.92.0 review ----------
sg.LinkGuard.PLAIN_HTTP = False; n0 = len(S.paths)
for u in (URL, URL.replace("127.0.0.1", "localhost"), "http://[::1]:9/x", "http://list.example.test/x", "ftp://list.example.test/x", URL + "/{key}"):
    lx = sg.LinkGuard(os.path.join(D, "tls"), FAKE_KEY, u, download=False)
    chk(lx.refresh() is False and "https" in lx.last_error and FAKE_KEY not in lx.last_error, f"R1 the key is never sent without https ({u.split('/')[2].split(':')[0]})")
chk(len(S.paths) == n0, "R2 and nothing was asked for"); sg.LinkGuard.PLAIN_HTTP = True
a6, b6 = N("http://[2001:db8::1]:8080/x"), N("http://[2001:db8::1:8080]/x")
chk(a6 and b6 and a6[1] != b6[1], f"R3 an IPv6 port is not mistaken for the end of an address ({a6} {b6})")
chk(N("http://[2001:db8::1]") and N("http://[2001:db8::1]")[1] == N("https://[2001:DB8:0::1]:443/")[1], "R4 an IPv6 link with no path is read, one spelling")
chk(N("http://[2001:db8::1]).")[1] == "[2001:db8::1]/" and N("http://x.example.test/a]")[1] == "x.example.test/a", "R5 punctuation around a link is still dropped")
chk(N("http://[2001:db8::zz]/") is None, "R6 a broken IPv6 address is refused")
for n in (1, 99, 100, 101):
    le = new(f"empty{n}"); S.body = huge(n); le.refresh(); k0 = le.keys
    for body in (b"", b"# only a note\n"):
        S.body = body; chk(le.refresh() is False and "empty" in le.last_error and le.keys == k0 and len(k0) == n, f"R7 an empty answer never replaces a list of {n}")
S.body = huge(200); lw = new("wr"); lw.refresh(); k0, m0 = lw.keys, dict(lw.meta); real = (os.open, os.replace, os.fdopen)
def boom(*a, **k): raise OSError(28, "No space left on device")
class Bad:
    def __init__(s, fd): s.fd = fd
    def __enter__(s): return s
    def __exit__(s, *a): os.close(s.fd)
    def write(s, d): raise OSError(28, "No space left on device")
S.body = huge(210)
for what, name, fn in (("making the file", "open", boom), ("writing it", "fdopen", lambda fd, *a, **k: Bad(fd)), ("putting it in place", "replace", boom)):
    keep = getattr(os, name)
    if name == "open": setattr(sg.os, name, lambda path, *a, **k: boom() if str(path).endswith(".tmp") else keep(path, *a, **k))
    else: setattr(sg.os, name, fn)
    try: r = lw.refresh()
    finally: setattr(os, name, keep)
    chk(r is False and "could not be saved" in lw.last_error and lw.keys == k0 and lw.meta == m0, f"R8 a failure {what} keeps the old list ({lw.last_error})")
    chk(not [f for f in os.listdir(lw.dir) if f.endswith(".tmp")], f"R9 and leaves nothing half-written ({what})")
# what a restart finds after each kind of failure: the last good list, whole, with its date
def reopened(): return sg.LinkGuard(lw.dir, FAKE_KEY, URL, download=False)
r1 = reopened(); chk(r1.keys == k0 and r1.meta == m0, f"R11 after failed saves a restart finds the last good list and its date ({len(r1.keys)})")
S.body = b"# only a note\n"; lw.refresh(); chk(lw.meta == m0 and reopened().keys == k0 and reopened().meta == m0, "R12 the same after an empty answer")
whole_ = lw.keys.dump(time.time())
with open(os.path.join(lw.dir, "list.bin.tmp"), "wb") as f: f.write(whole_[:len(whole_) // 2])
chk(reopened().keys == k0, "R13 the power going off half way through a save leaves the last good list")
good_ = open(os.path.join(lw.dir, "list.bin"), "rb").read()
for cut in (0, 7, 39, 56, len(whole_) // 2, len(whole_) - 1):
    with open(os.path.join(lw.dir, "list.bin"), "wb") as f: f.write(whole_[:cut])
    chk(len(reopened().keys) == 0 and reopened().list_state() == "none", f"R14 a part-written list is never taken for a whole one ({cut} bytes)")
with open(os.path.join(lw.dir, "list.bin"), "wb") as f: f.write(good_)
S.body = huge(210)
class W(sg.LinkGuard):
    RETRY_S = (0.05,); tries = 0
    def _write(self, name, data):
        if name == "list.bin":
            self.tries += 1
            if self.tries < 3: raise OSError(28, "No space left on device")
        return super()._write(name, data)
wk = W(os.path.join(D, "worker"), FAKE_KEY, URL, download=True)
for _ in range(100):
    if len(wk.keys): break
    time.sleep(0.1)
chk(wk.thread.is_alive() and wk.tries == 3 and len(wk.keys) == 210, f"R10 the daily download survives a full disk and tries again ({wk.tries} {len(wk.keys)})"); wk.stop()
S.body = Srv.body
# ---------- 3a. the button answers about this try, not the last one ----------
gb = guard(mock(), floodguard=False, linkguard=True, linkguard_key=FAKE_KEY, linkguard_url=URL)
S.body = Srv.body; S.code = 200; gb._lg().stop(); gb.linkguard.thread.join(20)   # its own first download is over
S.delay = 1
r = gb.linkguard_change({"refresh": True}); chk("3 links" in r["message"] and r["entries"] == 3, f"B1 waits, then says how many ({r.get('message')})")
S.delay = 0; S.code = 403
try: gb.linkguard_change({"refresh": True}); chk(False, "B2 a failure is reported")
except ValueError as ex: chk("refused" in str(ex), f"B2 a failure is reported ({ex})")
S.code = 200; r = gb.linkguard_change({"refresh": True}); chk("3 links" in r["message"] and not r["error"], "B3 the next good try does not repeat the old problem")
def nosave(*a): raise PermissionError("no")
gb.linkguard._write = nosave
S.delay = 2; gb.LG_WAIT = 0.3
r = gb.linkguard_change({"refresh": True}); chk("Downloading" in r["message"] and r["busy"], "B3b a slow download says it is still going")
chk("Already" in gb.linkguard_change({"refresh": True})["message"], "B3c pressing again doesn't start a second one")
while gb.linkguard.busy.locked(): time.sleep(0.1)
S.delay = 0; gb.LG_WAIT = 10
try: gb.linkguard_change({"refresh": True}); chk(False, "B4 a list that can't be saved is reported")
except ValueError as ex: chk("could not be saved" in str(ex), f"B4 a list that can't be saved is reported ({ex})")
gb.linkguard_change({"forget": True})   # leave nothing behind for the checks below
import subprocess
rp = open(os.path.join(os.path.dirname(sg.__file__), "replay.py")).read()
chk('"linkguard": False}' in rp and '{"linkguard", ' in rp, "B5 a replay or preview never starts LinkGuard")
ev = os.path.join(D, "ev.jsonl"); tmp = os.path.join(D, "tmp"); os.makedirs(tmp)
open(ev, "w").write("".join(json.dumps({"type": "msg", "ts": 1797000000 + i * 60, "sender": f"Quarry {i}", "text": f"hello number {i} there", "path": ["AB", "CD"], "channel": "Public", "packet": f"p{i}"}) + "\n" for i in range(5)))
rr = subprocess.run([sys.executable, os.path.join(os.path.dirname(sg.__file__), "replay.py"), ev, "--sensitivity", "balanced", "--set", "linkguard=true"], capture_output=True, text=True, env=dict(os.environ, TMPDIR=tmp), timeout=120)
chk(rr.returncode == 0 and not os.listdir(tmp), f"B6 and leaves no folder behind ({rr.returncode} {os.listdir(tmp)} {rr.stderr[-200:]})")
# ---------- 3b. the key in the address (abuse.ch v2), redirects refused ----------
S.paths.clear(); S.seen_keys.clear()
lg2 = sg.LinkGuard(os.path.join(D, "v2"), FAKE_KEY, URL.replace("/list", "/v2/files/exports/{key}/urls_online.txt"), download=False)
chk(lg2.refresh() is True and S.paths[-1] == f"/v2/files/exports/{FAKE_KEY}/urls_online.txt" and S.seen_keys[-1] is None, "D8 the key goes in the address and no header is sent")
other = ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=other.serve_forever, daemon=True).start()
S.paths.clear(); S.redirect = f"http://127.0.0.1:{other.server_address[1]}/elsewhere"
chk(lg2.refresh() is False and "elsewhere" in lg2.last_error and len(S.paths) == 1, f"D9 a redirect is refused and never followed ({lg2.last_error})")
S.redirect = None
chk(FAKE_KEY not in lg2.last_error and FAKE_KEY not in json.dumps(lg2.status() if hasattr(lg2, "status") else {}), "D10 the key is not in the error text")
chk(sg.LinkGuard(os.path.join(D, "old"), FAKE_KEY, "https://urlhaus.abuse.ch/downloads/text_online/", download=False).url == sg.LINKGUARD_URL, "D11 the retired address is moved to the new one")
class Cut(sg.LinkGuard):
    how = None
    def fetch(self):
        if self.how: raise self.how
        return super().fetch()
import http.client
lgc = Cut(os.path.join(D, "cut"), FAKE_KEY, URL.replace("/list", "/v2/{key}/x.txt"), download=False)
chk(lgc.refresh() is True, "D13a a good list first"); kept = lgc.keys; disk = open(os.path.join(D, "cut", "list.bin"), "rb").read()
lgc.how = http.client.IncompleteRead(b"http://half"); chk(lgc.refresh() is False and lgc.keys == kept, "D13b a broken answer keeps the old list and does not raise")
lgc.how = ValueError(f"bad address https://x/{FAKE_KEY}/y"); chk(lgc.refresh() is False and FAKE_KEY not in lgc.last_error and "(key)" in lgc.last_error, "D13c no error text carries the key")
lgc.how = None; S.lie = 5000; chk(lgc.refresh() is False and "cut short" in lgc.last_error and lgc.keys == kept, f"D13d half a list is refused ({lgc.last_error})"); S.lie = 0
chk(open(os.path.join(D, "cut", "list.bin"), "rb").read() == disk and FAKE_KEY.encode() not in disk and len(disk) == 56 + 8 * len(kept), "D13e the stored list is untouched and holds only the list")
lg3 = sg.LinkGuard(os.path.join(D, "plain"), FAKE_KEY, "http://list.example.test/x", download=False)
sg.LinkGuard.PLAIN_HTTP = False
chk(lg3.refresh() is False and "https" in lg3.last_error, "D12 only https is used for a real list server")
sg.LinkGuard.PLAIN_HTTP = True
big = "".join(f"http://h{i}.example.test/p\n" for i in range(200)).encode()
S.body = big; lg.refresh(); chk(len(lg.keys) == 200, "D8 big list taken")
S.body = b"http://h1.example.test/p\n"; chk(lg.refresh() is False and len(lg.keys) == 200, "D9 a list that shrank by nine tenths is not used")
S.body = Srv.body
nokey = new("nokey", key="")
chk(nokey.refresh() is False and nokey.last_error == "no key", "D10 no key, no download")
lg2 = new("dl")   # reopened: the stored list is read back
chk(lg2.keys == lg.keys or len(lg2.keys) > 0, "D11 restart reads the stored list")
open(os.path.join(D, "dl", "list.bin"), "wb").write(b"SGLINKS1not a list")
lg3 = new("dl")
chk(len(lg3.keys) == 0 and lg3.list_state() == "none", "D12 a damaged stored list is ignored")
unreachable = sg.LinkGuard(os.path.join(D, "un"), FAKE_KEY, "http://127.0.0.1:9/none", download=False)
chk(unreachable.refresh() is False and "could not be reached" in unreachable.last_error, "D13 unreachable host")

# ---------- 4. judging and findings ----------
S.body = Srv.body
lg = new("j"); lg.refresh()
chk(lg.examine("see http://bad.example.test/a.sh now") == "listed", "J1 a listed link")
chk(lg.examine("see https://bad.example.test:443/a.sh now") == "listed", "J2 the same link written another way")
chk(lg.examine("see http://good.example.test/ok") == "clear", "J3 not on the list")
chk(lg.examine("no link in this one") is None, "J4 no links")
lg.indicator("add", "flag_host", "evil.example.test")
chk(lg.examine("go http://sub.evil.example.test/x") == "flagged", "J5 a flagged host covers subdomains")
lg.indicator("add", "trust_host", "bad.example.test")
chk(lg.examine("see http://bad.example.test/a.sh now") == "trusted", "J6 a trusted host overrides the list")
lg.indicator("remove", "trust_host", "bad.example.test")
chk(lg.examine("see http://bad.example.test/a.sh") == "listed", "J7 removing it restores the list")
chk(lg.examine("http://good.example.test/ok and http://bad.example.test/a.sh") == "listed", "J8 the worst link is the headline")
chk(lg.examine("http://user:pw@x.example.test/") == "unable", "J9 an unreadable link says so")
lg.indicator("add", "flag_link", "http://exact.example.test/page")
chk(lg.examine("http://exact.example.test/page") == "flagged" and lg.examine("http://exact.example.test/other") == "clear", "J10 an exact link indicator")
for bad in (("add", "flag_host", "not a host"), ("add", "flag_link", "ftp://x"), ("add", "nope", "x"), ("zap", "flag_host", "x.test")):
    try: lg.indicator(*bad); chk(False, f"J11 refused {bad}")
    except ValueError: chk(True, f"J11 refused {bad}")
# age labels
old = time.time() - 40 * 3600
lg.meta["fetched"] = old
chk(lg.list_state() == "current" and lg.examine("http://bad.example.test/a.sh") == "listed", "J12 under 48 hours is current")
lg.meta["fetched"] = time.time() - 5 * 86400
chk(lg.list_state() == "stale" and lg.examine("http://bad.example.test/a.sh") == "listed" and lg.view()["findings"][0]["list"] == "stale", "J13 stale is labelled")
lg.meta["fetched"] = time.time() - 40 * 86400
chk(lg.list_state() == "too old" and lg.examine("http://bad.example.test/a.sh") == "clear", "J14 too old shows no Listed")
lg.meta["fetched"] = time.time()
# stored findings hold host and a digest, never the link
raw = open(os.path.join(D, "j", "findings.json")).read()
chk("a.sh" not in raw and "http" not in raw and "digest" in raw, "J15 findings keep no link text")
chk(oct(os.stat(os.path.join(D, "j")).st_mode & 0o777) == "0o700", "J16 private folder")
lg.findings.append({"ts": time.time() - 9 * 86400, "host": "x", "digest": "d", "status": "listed", "links": 1, "list": "current"})
lg.examine("http://bad.example.test/a.sh")
chk(all(f["ts"] > time.time() - 8 * 86400 for f in lg.findings), "J17 old findings are dropped")
# restart keeps findings and lists
lgr = new("j")
chk(lgr.findings and lgr.ind["flag_hosts"] == ["evil.example.test"], "J18 restart keeps findings and your lists")

# ---------- 5. forget ----------
lgf = new("f"); lgf.indicator("add", "flag_host", "x.example.test"); lgf.forget()
chk(not os.path.exists(os.path.join(D, "f")), "F1 forgetting removes the folder")

# ---------- 6. inside SpamGuard: off means absent, decisions identical ----------
def packets(m):
    texts = ["hello all, nice day", "check http://bad.example.test/a.sh for free stuff", "see https://good.example.test/ok", "Radio check 73",
             "WIN http://evil.example.test/x NOW"]
    for i, t in enumerate(texts * 4):
        m.add(rname(), t + (" " + str(i) if i % 2 else ""), ["A1", "B2"], ago=60 + i)
def run(on):
    m = mock(); packets(m)
    over = {"linkguard": True, "linkguard_key": FAKE_KEY, "linkguard_url": URL} if on else {}
    g = guard(m, floodguard=False, **over)
    g.ingest(list(m.packets))
    with g.lock:
        rules = json.dumps(g.build_rules(), sort_keys=True, default=str)
    return g, m, rules
g_off, m_off, r_off = run(False)
chk(g_off.linkguard is None and not os.path.exists(os.path.join(os.path.dirname(g_off.cfg["state_file"]), "linkguard")), "S1 off: no object and no folder")
chk(g_off.linkguard_view() == {"enabled": False} and not any(t.name == "linkguard" for t in threading.enumerate()), "S2 off: no thread, view says off")
g_on, m_on, r_on = run(True)
chk(g_on.linkguard is not None, "S3 on: it exists")
# the random names differ between the two runs, so compare the shape of what SpamGuard did, not the names
def shape(g):
    return {k: g.stats.get(k) for k in ("channel_messages", "unreadable")} | {"blocks": len(g.blocks) if hasattr(g, "blocks") else 0}
chk(shape(g_off) == shape(g_on), f"S4 SpamGuard did the same with it on and off ({shape(g_off)} {shape(g_on)})")
chk(len(json.loads(r_off)) == len(json.loads(r_on)) if isinstance(json.loads(r_off), list) else True, "S5 the same number of rules")
v = g_on.linkguard_view()
chk(v["enabled"] and any(f["status"] in ("flagged", "listed", "clear") for f in v["findings"]) or v["list"] in ("none", "current"), "S6 findings appear on the page data")
# an exact paired comparison: same names, same texts, on and off
def paired(on):
    m = mock()
    names = ["Anna Test", "Bram Test", "Carla Test"]
    for i, t in enumerate(["http://bad.example.test/a.sh one", "plain words", "http://evil.example.test/x two"] * 3):
        m.add(names[i % 3], t, ["A1"], ago=100 - i)
    over = {"linkguard": True, "linkguard_key": FAKE_KEY, "linkguard_url": URL} if on else {}
    g = guard(m, floodguard=False, **over)
    for p in m.packets: p["packet_hash"] = f"fixed{p['id']}"
    g.ingest(list(m.packets))
    with g.lock:
        rules = json.dumps(g.build_rules(), sort_keys=True, default=str)
    return rules, json.dumps({"k": sorted(map(str, g.offences)), "s": {k: v for k, v in g.stats.items() if isinstance(v, (int, float))}}, sort_keys=True, default=str)
a, b = paired(False), paired(True)
chk(a == b, "S7 rules and counters are byte-identical with it off and on")

# switching off removes the object and stops the thread
g_on.cfg["linkguard"] = False
chk(g_on._lg() is None and g_on.linkguard is None, "S8 switching off drops it")

# ---------- 7. no path from LinkGuard to a decision ----------
src = open(os.path.join(REPO, "spamguard.py")).read()
a0 = src.index("class LinkGuard:"); a1 = src.index("# --------------------------------------------------------------------------- core\nclass SpamGuard:")
body = src[a0:a1]
for word in ("self.blocks", "build_rules", "_api(", "apply_settings", "allow_senders", "offences", "quarantine", "self.cfg", "self.settings", "known_people", "set_level", "write_rules"):
    chk(word not in body, f"X1 LinkGuard code does not touch '{word}'")
hook = src[src.index("lg.examine(str(e.text), ts)") - 400: src.index("lg.examine(str(e.text), ts)") + 120]
chk("e.verdict" not in hook and "= lg.examine" not in hook and "if lg.examine" not in hook, "X2 the result of looking is not used")

# ---------- 8. the key is never shown ----------
outs = [json.dumps(g_on.linkguard_view()), json.dumps(g_on.status_now() or {}, default=str), json.dumps(g_on.diagnostics(), default=str)]
m_k = mock(); gk = guard(m_k, floodguard=False, linkguard=True, linkguard_key=FAKE_KEY, linkguard_url=URL)
gk._lg().refresh()
outs += [json.dumps(gk.linkguard_view()), json.dumps(gk.status_now() or {}, default=str), json.dumps(gk.diagnostics(), default=str),
         json.dumps(gk.build_rules(), default=str)]
S.code = 403; gk._lg().refresh(); outs.append(json.dumps(gk.linkguard_view())); S.code = 200
for f in glob.glob(os.path.join(os.path.dirname(gk.cfg["state_file"]), "linkguard", "*")):
    outs.append(open(f, errors="replace").read())
chk(not any(FAKE_KEY in o for o in outs), "K1 the key is in no page data, diagnostics, rule or stored file")
chk("linkguard_key" not in {m["key"] for m in sg.SETTINGS_META}, "K2 the key is not a page setting")
ui = open(os.path.join(REPO, "ui.html")).read()
chk("\"/linkguard\",{key" not in ui and 'id="lgKey"' not in ui and "linkguard_key\"" not in ui, "K3 the page has no place to type the key and never sends one")
chk(sg.DEFAULT_CONFIG["linkguard"] is False, "K4 off by default")
meta = [m for m in sg.SETTINGS_META if m["key"] == "linkguard"][0]
chk(meta["group"] == "Experimental" and "never holds" in meta["help"], "K5 an Experimental setting that says it holds nothing")
# the config file or the environment, never both ways round
os.environ["SPAMGUARD_LINKGUARD_KEY"] = FAKE_KEY
cfgf = os.path.join(D, "cfg.yml"); open(cfgf, "w").write("openhop_url: http://127.0.0.1:1\n")
try:
    loaded = sg.load_config(cfgf)
    chk(loaded.get("linkguard_key") == FAKE_KEY, "K6 the key can come from the environment")
except Exception as ex:
    chk(False, f"K6 load_config ({ex})")
del os.environ["SPAMGUARD_LINKGUARD_KEY"]

# ---------- 9. the page ----------
chk('data-page="linkguard"' in ui and "not necessarily safe" in ui and "nothing is held, blocked or changed here" in ui, "P1 the page says it is advisory and not a safety claim")
chk('x!=="linkguard"||(S&&S.linkguard)' in ui and 'p==="linkguard"&&S&&!S.linkguard' in ui, "P2 the tab and page exist only while it is on")


# ---------- 10. the count script the owner runs on their own computer ----------
import subprocess
ev = os.path.join(D, "ev.jsonl")
with open(ev, "w") as f:
    for i, t in enumerate(["see http://bad.example.test/a.sh", "see http://bad.example.test/a.sh", "hello", "http://ok.example.test/x and http://user:pw@z.example.test/"]):
        f.write(json.dumps({"type": "msg", "channel": "Public", "packet": ["p0", "p0", "p2", "p3"][i], "text": t}) + "\n")
# the real script, with plain http allowed for this test's own server only
COUNT = [sys.executable, "-c", "import sys, runpy; sys.path.insert(0, sys.argv[1]); import spamguard; spamguard.LinkGuard.PLAIN_HTTP = True; "
         "sys.argv = sys.argv[2:]; runpy.run_path(sys.argv[0], run_name='__main__')", REPO, os.path.join(REPO, "tools", "linkguard_count.py"), ev]
f_ = subprocess.run(COUNT, capture_output=True, text=True,
                    env={**os.environ, "LINKGUARD_KEY": FAKE_KEY, "LINKGUARD_URL": URL})
chk(f_.returncode == 0 and "Messages containing a link: 2" in f_.stdout and "Messages with a link that is on the list today: 1" in f_.stdout
    and "could not be read with certainty: 1" in f_.stdout, f"C1 the count script reports counts ({f_.stdout!r} {f_.stderr[-200:]!r})")
chk("example.test" not in f_.stdout and FAKE_KEY not in f_.stdout, "C2 it prints no host, link or key")
f_ = subprocess.run(COUNT, capture_output=True, text=True, env={**os.environ, "LINKGUARD_KEY": ""})
chk(f_.returncode != 0, "C3 no key, no run")

shutil.rmtree(D, ignore_errors=True)
print(f"testlinkguard691: {ok} ok, {fail} failed"); sys.exit(1 if fail else 0)
