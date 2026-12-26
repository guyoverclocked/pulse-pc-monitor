"""Mobile UI QA with deterministic test readings. No fixture is bundled in the clients."""

import os
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from sample_readings import fixture

url = os.environ.get("PULSE_TEST_URL", "http://127.0.0.1:8765")
out = Path(os.environ.get("SCREEN_DIR", "/tmp"))


with sync_playwright() as pw:
    b = pw.chromium.launch(
        executable_path=os.environ.get("CHROMIUM", "/usr/bin/chromium")
    )
    page = b.new_page(
        viewport={"width": 390, "height": 844},
        is_mobile=True,
        has_touch=True,
        service_workers="block",
    )
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    payload = fixture()

    def delay(route):
        time.sleep(0.31)
        route.fulfill(json=payload)

    page.route("**/live", delay)
    page.goto(url)
    page.wait_for_selector("#state.live", timeout=10000)
    assert "CPU + GPU" in page.locator("#powerLabel").inner_text()
    page.screenshot(path=out / "Overview.png")
    page.locator(".card").first.click()
    page.wait_for_selector("dialog[open]")
    assert "Peak" in page.locator("dialog").inner_text()
    page.screenshot(path=out / "History.png")
    page.locator("#done").click()
    for tab in ("processes", "hardware", "alerts"):
        page.locator("[data-page=" + tab + "]").click()
        page.screenshot(path=out / (tab.capitalize() + ".png"))
        if tab == "processes":
            assert page.locator("#list button").count() == 6
            page.locator("#all").click()
            assert page.locator("#list button").count() == 7
            page.locator("#query").fill("101")
            page.locator("#list button").first.click()
            assert "34 threads" in page.locator("dialog").inner_text()
            page.locator("#done").click()
            page.locator("#query").fill("")
            page.locator("#apps").click()
        if tab == "hardware":
            assert "1350 RPM" in page.locator("#specs").inner_text()
        if tab == "alerts":
            assert "96%" in page.locator("#notices").inner_text()
    page.locator("[data-page=overview]").click()
    for w in (320, 360, 412, 768, 820, 1280):
        page.set_viewport_size({"width": w, "height": 880})
        page.wait_for_timeout(150)
        assert page.evaluate("document.body.scrollWidth<=innerWidth"), w
    page.screenshot(path=out / "Desktop.png")
    payload["age"] = 18
    page.wait_for_selector("#state:not(.live)", timeout=5000)
    payload["age"] = 0.1
    page.wait_for_selector("#state.live", timeout=5000)
    assert not errors, errors
    b.close()
    print(
        "Graph details, search, groups, hardware, alerts, stale rejection and six viewport sizes passed"
    )
