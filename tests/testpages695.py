# 6.95.0: what the pages say, found by reading them on a busy repeater. In the browser, with made-up data.
import sys, os, asyncio, re, difflib, collections
exec(open("demo_setup.py").read().replace("18171", "18195"))
ok = fail = 0
def check(c, msg):
    global ok, fail
    if c: ok += 1
    else: fail += 1; print("FAIL", msg)
SHOTS = os.environ.get("SHOTS")
now = time.time(); g.apply_settings({"mode": "protect", "evidence_log": True, "find_channel_names": True, "auto_timeout": True, "bot_broadcasts": "watch", "show_experimental": True})
for i, n in enumerate(["Quarry Ann", "Quarry Bob", "Canyon Lee"]): g.known[n] = [now - 9 * 86400, now - 3600 * i, 30]
add = lambda k, kind, v, why, src, ttl, **kw: g._add_block(k, kind, v, why, src, channel=kw.pop("channel", None), ttl=ttl, extra=kw or None)
add("timeout:q1", "burst", "Quarry Max", "You marked this name as spam", "timeout", 6 * 3600, channel="Public")
add("timeout:q2", "burst", "Quarry Moe", "You marked this name as spam", "timeout", 6 * 3600, channel="Public"); g.blocks["timeout:q2"]["expires"] = now + 3650 * 86400
add("ptype:6:C4", "ptype", {"ptype": 6, "hop": "C4"}, "22 flooded group data came through this repeater in 120 minutes", "source-auto", 7200)
for b in g.blocks.values(): b["created"] = now - 3 * 86400
for i in range(3): g.node_ids[f"C4{i:02d}00AA"] = now - 600
g._add_block("text:gold", "text", "limited gravel offer tonight", "Sent under 3 different names", "campaign", channel="Public"); g.blocks["text:gold"].update(hits=3, last_hit=now - 7200)
g.fg.update(ready=now - 9 * 86400, limit=18, since=now - 8.5 * 86400, peak=52.0, busy_now=40.0, share_now=.7); g.fg_can_act = lambda: True; g.attack_on = lambda *a, **k: False; g.fg_decide = lambda *a, **k: False
day = g._day_key(now); g.daily[day] = {"c": 400, "fc": 90000, "kc": 300, "kr": 60, "kn": 20, "rl": 14, "bx": 9}
g.resends.append((now - 60, 700.0, "x")); g.pubbot_on = True
log = [("newnames:Public", "newnames", "newname-flood", f"Quarry {i}", "hello there everyone") for i in range(4)] + [("slowrepeat:6bfab9ca36", "repeat", "slowrepeat", "Quarry Max", "buy gravel now, last chance")] * 3 \
    + [("text:ebcefcf214", "text", "campaign", f"Quarry {i}", "free gravel for everyone tonight") for i in range(3)] + [("timeout:q1", "burst", "timeout", "Quarry Max", "hm"), ("text:gold", "text", "campaign", "Quarry Zed", "limited gravel offer tonight, be quick")]
rows = [{"ts": now - 7200 - i, "sender": n, "text": t, "path": ["C4", "9D"], "channel": "Public", "packet": f"QP{i}", "caught_by": k, "caught_kind": kind, "caught_source": src} for i, (k, kind, src, n, t) in enumerate(log)]
real_rows = g._q_rows; g._q_rows = lambda days: (rows + real_rows(days)[0], "log")
g.loop_beat = time.time()
def beat():
    while True: g.loop_beat = time.time(); time.sleep(2)
threading.Thread(target=beat, daemon=True).start()
PAGES = "overview messages blocks floodguard fgsettings people channels sources activity campaigns evidence settings display health updates help".split()

# ---- the People page works out look-alike names for everyone on watch: quicker, and exactly the same answers
random.seed(3); L = g.LOOKALIKE_RATIO
pool = [random.choice(("Alder", "Birch", "Cedar", "Rowan")) + " " + random.choice(("Base", "Mobile", "Tdeck", "Home")) + str(random.randint(1, 60)) for _ in range(500)] + [rname(random.randint(3, 14)) for _ in range(200)]
g2 = guard(mock())
for n in pool: g2.known[n] = [now - 86400, now - random.random() * 86400, 5]
def slow(name):
    k = g2._lookalike_key(name); out = []
    for n, v in g2.known.items():
        k2 = g2._lookalike_key(n)
        if len(k) >= 6 and n != name and len(k2) >= 6 and difflib.SequenceMatcher(None, k, k2).ratio() >= L: out.append((float(v[1]), n, round(100 * difflib.SequenceMatcher(None, k, k2).ratio())))
    return [(n, p) for _, n, p in sorted(out, reverse=True)[:10]]
check(all(g2.lookalike_names(n, now, scores=True) == slow(n) for n in pool[:80] + pool[500:540]), "the quick way finds the same look-alikes as comparing everything")

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page(viewport={"width": 1100, "height": 1000}); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        hold = asyncio.Event()
        async def slow_status(route): await hold.wait(); await route.continue_()
        await pg.route("**/status*", slow_status); await pg.goto("http://127.0.0.1:18195/#/overview"); await pg.wait_for_timeout(600)
        vis = "e=>getComputedStyle(e).visibility"
        check(await pg.eval_on_selector("#lvl", vis) == "hidden" and await pg.eval_on_selector("#modeSeg", vis) == "hidden" and await pg.eval_on_selector("#hero", vis) == "visible", "nothing that looks like a setting shows before the real values arrive")
        hold.set(); await pg.wait_for_timeout(2500)
        check(await pg.eval_on_selector("#lvl", vis) == "visible" and await pg.eval_on_selector("#modeSeg [aria-pressed=true], #modeSeg .on", "e=>e.textContent") == "Protect", "then they do")
        T = lambda s: pg.inner_text(s)
        hero = await T("#hero"); check(hero.lower().count("last 24 hours") <= 2 and "sends in the last 24 hours" not in hero, f"'in the last 24 hours' isn't said twice in one line ({hero[-160:]})")
        t = await T("#plain4"); check("No sign of a new one. The radio has been busy for 8 days" in t, f"a radio busy for days is not called an attack ({t[:200]})")
        t = await T("#heldSumSec") if await pg.query_selector("#heldSumSec") else await T(".page[data-page=overview]")
        check("(3.5%)" in t, "the share let go is of messages, not of messages and flood packets together (%s)" % re.findall(r"[\d,]+ released[^,]*", t))
        check("1 stays until removed" in t and not re.search(r"\d{4} days left", t), "a hold that stays isn't given thousands of days")
        t = await T("#mixSec") if await pg.query_selector("#mixSec") else await T(".page[data-page=overview]")
        check("Floods of new names" in t and "Time-outs and busy names" in t, "the big groups have names, not 'Other rules'")
        m = await pg.evaluate("()=>[...document.querySelectorAll('#workTiles div')].map(x=>x.textContent)"); check(not any("per 1,000 reviewed" in x and float(re.sub(r"[^\d.]", "", x.split("of your")[0]) or 0) > 1000 for x in m), f"no 'per 1,000' above 1,000 ({m})")
        await pg.evaluate("()=>localStorage.setItem('sgadv','1')"); await pg.goto("http://127.0.0.1:18195/#/blocks"); await pg.reload(); await pg.wait_for_timeout(2500); t = await T(".page[data-page=blocks]")
        nums = re.findall(r"openHop rule ([\d, ]+)", t)[:3]; check(len(set(nums)) == 3, f"each FloodGuard line has its own rule numbers ({nums})")
        check("people SpamGuard knows still get through. Lifts" not in t and "People's messages still get through" in t, "what the busy limit spares is right")
        check(re.search(r"everything from Quarry Moe on Public", t, re.I) and re.search(r"everything from Quarry Max for a while on Public", t, re.I), "'for a while' only where it ends")
        check("Caught 0 packets" in t, "packets are called packets")
        check("the others stay until you remove them" in t, "not every quiet block ends by itself")
        rep = await T("#ruleRep"); check(not re.search(r"[a-z]+:[0-9A-Za-z>#]{2,}", rep) and "New names on Public" in rep and "More copies of a message from Quarry Max" in rep and 'like "free gravel' in rep, f"blocks that have ended are in plain words ({rep[:300]})")
        check("You said 0" not in rep and not re.search(r"Holds for [\d.]{4,} hours", rep), "no '0 were spam and 0 were not', no hundreds of hours")
        # ---- finding a block
        U = "http://127.0.0.1:18195/#/"
        find = lambda q: pg.fill("#blkFind", q)
        async def rows():
            await pg.wait_for_timeout(450); return await pg.eval_on_selector_all("#blocks > li", "e=>e.map(x=>x.innerText)")
        n0 = len(await rows()); rid = g.rule_numbers(g.blocks["text:gold"])[0]; fid = g.rule_ids["flood:advert"]
        for q, want in (("gravel offer", "limited gravel offer"), (str(rid), "limited gravel offer"), ("Hi all, LIMITED gravel offer tonight, only here", "limited gravel offer"), ("quarry max", "Quarry Max"), (str(fid), "Adverts from")):
            await find(q); r = await rows(); check(r and all(want.lower() in x.lower() for x in r) and len(r) < n0, f"finding '{q[:30]}' shows only what it should ({[x[:50] for x in r]})")
        await find("zebra crossing"); r = await rows(); check("No block matches" in await T("#blkFindNote") and len(r) == 1, "and says so when nothing matches")
        kp = next((x[0] for x in g.rule_summary["rules"] if "known-people" in str(x[1])), None)
        if kp: await find(str(kp)); await rows(); check(f"Rule {kp} isn't a block" in await T("#blkFindNote"), "a rule number that isn't a block is explained: %s" % await T("#blkFindNote"))
        await pg.click("#blkFindClear"); check(len(await rows()) == n0 and await pg.input_value("#blkFind") == "", "one press shows them all again")
        # ---- a message leads to its block, the block to its messages, and a name to the person
        await pg.goto(U + "messages?f=stopped"); await pg.wait_for_timeout(1500); await pg.click("#qList li:has-text('limited gravel offer')"); await pg.wait_for_timeout(300)
        await pg.click("#qBlk"); r = await rows(); check(len(r) == 1 and "limited gravel offer" in r[0] and "stopped that message" in await T("#blkFindNote"), f"a stopped message leads to its block ({[x[:60] for x in r]})")
        await pg.click("#blocks [data-msgs]"); await pg.wait_for_timeout(1500); r = await pg.eval_on_selector_all("#qList li", "e=>e.map(x=>x.innerText)"); check(len(r) == 1 and "Quarry Zed" in r[0], f"and the block to the messages it stopped ({[x[:60] for x in r]})")
        await pg.click("#qClear"); await pg.wait_for_timeout(1200); check(await pg.locator("#qList li").count() > 1, "which clears like any other filter")
        await pg.click("#qList li:has-text('free gravel')"); await pg.wait_for_timeout(300); check("has since ended" in await T("#qDetail"), "a block that has gone is said to have ended")
        await pg.click("#qList li:has-text('Quarry Max')"); await pg.wait_for_timeout(300); await pg.click("#qDetail h3 a"); await pg.wait_for_timeout(1500); check(await pg.input_value("#pplFind") == "Quarry Max", "the name leads to the person")
        # ---- Advanced
        await pg.evaluate("()=>localStorage.setItem('sgadv','0')"); await pg.goto(U + "blocks"); await pg.reload(); await pg.wait_for_timeout(1500)
        check(await pg.is_visible("#neverBox") and not await pg.is_visible("#addBlockBox"), "sparing a phrase is there for everyone, making a block by hand stays in Advanced")
        g.blocks["dup:q"] = dict(g.blocks["text:gold"], kind="text", value="a very short lived copy", source="dedupe"); await pg.goto(U + "blocks?b=dup%3Aq"); await pg.reload(); await pg.wait_for_timeout(1500)
        check("very short lived copy" in " ".join(await rows()), "a link to a short-lived block works with Advanced off")
        await pg.goto(U + "evidence"); await pg.reload(); await pg.wait_for_timeout(500); check("part of Advanced" in await T("#toast"), "an address that needs Advanced says so")
        await pg.evaluate("()=>{ const a=document.createElement('a'); a.href='#/activity'; a.id='tst'; a.textContent='x'; document.querySelector('.page.on').prepend(a); }"); await pg.click("#tst"); await pg.wait_for_timeout(400)
        check(await pg.evaluate("()=>document.body.dataset.page") == "activity" and await pg.is_checked("#advToggle") and "now switched on" in await T("#toast"), "a link to an Advanced page opens it and says what it did")
        await pg.evaluate("()=>localStorage.setItem('sgadv','1')")
        await pg.goto("http://127.0.0.1:18195/#/health"); await pg.reload(); await pg.wait_for_timeout(1500); t = await T(".page[data-page=health]")
        check("route block(s)" not in t and "1-byte" not in t and re.search(r"\d+ blocks? goe?s?.{0,3}by a short repeater code", t), "the note about shared codes is plain, with the right number (%s)" % t[:300])
        check(len(re.findall("by a short repeater code", t)) == 1, "and said once"); rel = await T("#hRelease"); check(re.search(r"Warnings\s+\d+ to look at", rel, re.I), f"warnings are counted ({rel[-120:]})")
        n = sum(1 for m in sg.SETTINGS_META if m["group"] == "Experimental") - 1; check(f"2 of {n} on" in rel, f"every experimental setting is counted, however it is switched on ({re.findall(r'.. of .. on', rel)}, {n})")
        check(t.count("Saving what it learnt") <= 1, "one line about saving")
        await pg.goto(U + "overview"); await pg.wait_for_timeout(1200); t = await T("#plain4"); check("Health has" in t and "worth a look" in t, f"what Health has to say is mentioned on the Overview ({t[-160:]})")
        for w in (1100, 390):
            await pg.set_viewport_size({"width": w, "height": 900})
            for name in PAGES:
                await pg.goto(f"http://127.0.0.1:18195/#/{name}"); await pg.wait_for_timeout(700)
                over = await pg.evaluate("()=>document.documentElement.scrollWidth-innerWidth"); check(over <= 1, f"{name} at {w}: nothing runs off the side ({over})")
                if SHOTS: await pg.screenshot(path=f"{SHOTS}/{name}-{w}.png", full_page=True)
        check(not errs, f"no script errors ({errs[:3]})"); await b.close()
asyncio.run(main())
print(f"{ok} passed, {fail} failed"); sys.exit(1 if fail else 0)
