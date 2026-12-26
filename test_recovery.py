"""Run with a local agent. Exercise foreground event races and repeat outages."""

import os
import time

from playwright.sync_api import sync_playwright

url = os.environ.get("PULSE_TEST_URL", "http://127.0.0.1:8765")
with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=os.environ.get("CHROMIUM", "/usr/bin/chromium")
    )
    ctx = browser.new_context(
        viewport={"width": 360, "height": 760}, is_mobile=True, service_workers="block"
    )
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    page.wait_for_selector("#state.live", timeout=10000)
    page.evaluate("""() => {
        const real=window.fetch;
        window.fetch=(...args)=>{
            window.fetch=real;
            return new Promise(resolve=>window.releaseSlow=()=>resolve({
                ok:true, json:async()=>({...snapshot,host:'old-response'})
            }));
        };
        restart();
        restart();
    }""")
    page.wait_for_selector("#state.live", timeout=10000)
    page.evaluate("()=>window.releaseSlow()")
    page.wait_for_timeout(150)
    assert page.locator("#host").inner_text() != "old-response"
    print("Superseded responses were discarded")
    elapsed = []
    for trial in range(5):
        ctx.set_offline(True)
        page.wait_for_selector("#state:not(.live)", timeout=5000)
        start = time.monotonic()
        ctx.set_offline(False)
        page.wait_for_selector("#state.live", timeout=10000)
        elapsed.append(round(time.monotonic() - start, 3))
    print("Five simulated network returns in seconds", elapsed)
    assert max(elapsed) < 10
    page.evaluate("""() => {
        const real=window.fetch;
        window.fetch=(...args)=>{
            window.fetch=real;
            return Promise.resolve({ok:false,status:403});
        };
        document.querySelector('#host').dataset.auth='pending';
        new MutationObserver(()=>{
            if(document.querySelector('#state').textContent==='Access denied')
                document.querySelector('#host').dataset.auth='denied';
        }).observe(document.querySelector('#state'),{childList:true});
        restart();
    }""")
    page.wait_for_selector("#host[data-auth=denied]", timeout=5000)
    page.wait_for_selector("#state.live", timeout=5000)
    assert not errors, errors
    print("Permission denial and restoration passed")
    browser.close()
