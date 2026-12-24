# -*- coding: utf-8 -*-
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(r"C:\Users\russo\spb-route-reliability\docs\report-assets")
OUT.mkdir(parents=True, exist_ok=True)
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=EDGE, headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1.5)
    errors = []
    page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)

    page.goto("http://localhost:5500", wait_until="networkidle")
    page.wait_for_timeout(500)
    page.screenshot(path=str(OUT / "ui-login.png"))

    page.locator("#loginForm button[type=submit]").click()
    page.wait_for_selector("#dashboardSection:not([hidden])", timeout=15000)
    page.wait_for_timeout(2500)
    page.screenshot(path=str(OUT / "ui-dashboard.png"))

    page.locator("button[data-action=details]").first.click()
    page.wait_for_timeout(2500)
    page.locator("#tripDetailsSection").scroll_into_view_if_needed()
    page.wait_for_timeout(500)
    page.screenshot(path=str(OUT / "ui-trip-details.png"))

    page.locator("#updatesList").scroll_into_view_if_needed()
    page.wait_for_timeout(500)
    page.screenshot(path=str(OUT / "ui-updates.png"))

    # full page for reference
    page.screenshot(path=str(OUT / "ui-dashboard-full.png"), full_page=True)

    print("console_errors:", errors[:10])
    print("title:", page.title())
    browser.close()
