# The page says when it is opened unencrypted from another machine, and stays quiet on the repeater itself.
import sys, os, asyncio
exec(open("demo_setup.py").read())
ok=fail=0
def check(c,msg):
    global ok,fail
    if c: ok+=1
    else: fail+=1; print("FAIL",msg)
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch()
        pg=await b.new_page(); errs=[]; pg.on("pageerror",lambda e: errs.append(str(e)))
        await pg.goto("http://127.0.0.1:18171/"); await pg.wait_for_timeout(1500)
        check(not await pg.query_selector("#httpHint"),"no warning on the repeater itself (127.0.0.1)")
        # A made-up host name that this test routes to the demo server, so the page believes it is on another machine
        async def fwd(route):
            r=route.request
            resp=await route.fetch(url=r.url.replace("http://sg.test","http://127.0.0.1:18171"))
            await route.fulfill(response=resp)
        await pg.route("http://sg.test/**",fwd)
        await pg.goto("http://sg.test/"); await pg.wait_for_timeout(2000)
        hint=await pg.query_selector("#httpHint")
        check(hint is not None,"a warning from another address")
        if hint:
            t=await hint.text_content()
            check("not encrypted" in t and "VPN" in t,"it says what to do: "+t[:120])
            await pg.click("#httpHint button"); await pg.wait_for_timeout(200)
            check(not await pg.query_selector("#httpHint"),"it can be dismissed")
            await pg.reload(); await pg.wait_for_timeout(2000)
            check(not await pg.query_selector("#httpHint"),"and stays dismissed")
        check(not errs,"no page errors: %s"%errs)
        await b.close()
asyncio.run(main())
print(f"{ok} passed, {fail} failed")
raise SystemExit(1 if fail else 0)
