"""Start python agent.py --local before running this Playwright smoke test."""

import os
import time

from playwright.sync_api import sync_playwright

url = os.environ.get("PULSE_TEST_URL", "http://127.0.0.1:8765")
with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=os.environ.get("CHROMIUM", "/usr/bin/chromium")
    )
    ctx = browser.new_context(
        viewport={"width": 390, "height": 844},
        is_mobile=True,
        has_touch=True,
        service_workers="block",
    )
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    t = time.monotonic()
    page.goto(url)
    page.wait_for_selector("#state.live", timeout=10000)
    print("Load", round(time.monotonic() - t, 3), flush=True)
    assert page.evaluate("document.body.scrollWidth<=innerWidth")
    assert ctx.request.post(url + "/end", data=[1, 1]).status == 403
    assert ctx.request.get(url + "/live", headers={"Host": "bogus"}).status == 403
    page.locator("[data-page=processes]").click()
    page.locator("#all").click()
    page.locator("#query").fill("zzz-no-match")
    page.wait_for_selector("#empty")
    page.locator("#query").fill("")
    page.locator("#list button").first.click()
    page.wait_for_selector("dialog[open]")
    page.locator("#done").click()
    page.locator("#apps").click()
    page.locator("#sort button").last.click()
    page.wait_for_timeout(1100)
    page.screenshot(path="/tmp/pulse-live.png")
    ctx.set_offline(True)
    page.wait_for_selector("#state:not(.live)", timeout=5500)
    page.wait_for_selector("main", state="hidden", timeout=10500)
    assert not page.locator("#list button").count()
    print("Expired stale samples", flush=True)
    t = time.monotonic()
    ctx.set_offline(False)
    page.wait_for_selector("#state.live", timeout=10000)
    print("Online recovery", round(time.monotonic() - t, 3), flush=True)
    # Simulate a hung request without an OS offline/online event.
    page.evaluate("""() => {
      const real = window.fetch;
      window.fetch = (...args) => {
        window.fetch=real;
        return new Promise((resolve,reject) => {
          args[1].signal.addEventListener('abort',()=>{
            window.expired=true;
            reject(new Error('timeout'));
          });
        });
      };
      new MutationObserver(()=>{
        if(window.expired && !document.querySelector('#state.live')) document.body.dataset.interrupted='yes';
      }).observe(document.querySelector('#state'),{attributes:true});
    }""")
    t = time.monotonic()
    page.wait_for_selector("body[data-interrupted=yes]", timeout=6000)
    page.wait_for_selector("#state.live", timeout=5000)
    print("Hung request recovery", round(time.monotonic() - t, 3), flush=True)
    assert not errors, errors
    browser.close()
