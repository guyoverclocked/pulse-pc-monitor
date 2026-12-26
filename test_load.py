"""Replay a busy PC with a fixed 310 ms transport delay in a mobile viewport."""

import os
import statistics
import time

from playwright.sync_api import sync_playwright

url = os.environ.get("PULSE_TEST_URL", "http://127.0.0.1:8765")
with sync_playwright() as p:
    b = p.chromium.launch(
        executable_path=os.environ.get("CHROMIUM", "/usr/bin/chromium")
    )
    ctx = b.new_context(
        viewport={"width": 390, "height": 844}, is_mobile=True, service_workers="block"
    )
    sample = ctx.request.get(url + "/live").json()
    sample.pop("desktop", None)
    sample.update(
        age=0.7,
        rows=[
            [
                "Application " + str(i) + ".exe",
                1000 + i,
                (i % 9) / 10,
                40 + i,
                time.time() - 5,
                False,
                None,
                0.1,
                0.2,
                5,
                4,
            ]
            for i in range(300)
        ],
    )
    page = ctx.new_page()

    def simulate(route):
        time.sleep(0.31)
        route.fulfill(json=sample)

    page.route("**/live", simulate)
    trials = []
    for i in range(20):
        start = time.monotonic()
        page.goto(url)
        page.wait_for_selector("#state.live", timeout=10000)
        trials.append(time.monotonic() - start)
    print("20 simulated first loads, fixed 310 ms delay, 300 unique applications")
    print(
        "Median %.3f s, p95 %.3f s, max %.3f s"
        % (statistics.median(trials), sorted(trials)[18], max(trials))
    )
    page.locator("[data-page=processes]").click()
    assert page.locator("#list button").count() == 300
    page.locator("#query").fill("Application 299")
    assert page.locator("#list button").count() == 1
    print("Full list and live search passed.")
    b.close()
