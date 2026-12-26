import os
from pathlib import Path

from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.launch(
        executable_path=os.environ.get("CHROMIUM", "/usr/bin/chromium")
    )
    page = b.new_page(viewport={"width": 390, "height": 844})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "request",
        lambda req: (
            errors.append("External request") if req.url.startswith("http") else None
        ),
    )
    page.set_content(Path("Pulse-Demo.html").read_text())
    print(page.inner_text("header"), errors)
    page.locator(".card").first.click(timeout=3000)
    page.locator("#done").click()
    page.locator("[data-page=processes]").click()
    assert page.locator("#list button").count() == 6
    page.locator("[data-page=alerts]").click()
    assert "96%" in page.inner_text("#notices")
    page.locator("[data-page=hardware]").click()
    assert "1350 RPM" in page.inner_text("#specs")
    assert not errors, errors
    print("Interactive sample navigation and offline checks passed")
    b.close()
