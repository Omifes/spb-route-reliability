# -*- coding: utf-8 -*-
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(r"C:\Users\russo\spb-route-reliability\docs\report-assets")
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=EDGE, headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1.5)

    jacoco = Path(r"C:\Users\russo\spb-route-reliability\backend\target\site\jacoco\index.html")
    page.goto(jacoco.as_uri(), wait_until="networkidle")
    page.wait_for_timeout(500)
    page.screenshot(path=str(OUT / "jacoco-report.png"))
    print("jacoco title:", page.title())

    try:
        page.goto("https://github.com/Omifes/spb-route-reliability/actions",
                  wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(5000)
        page.screenshot(path=str(OUT / "github-actions.png"))
        print("actions title:", page.title())
    except Exception as exc:
        print("actions failed:", type(exc).__name__, exc)

    browser.close()
