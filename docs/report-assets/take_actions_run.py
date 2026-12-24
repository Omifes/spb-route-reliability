# -*- coding: utf-8 -*-
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(r"C:\Users\russo\spb-route-reliability\docs\report-assets")
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=EDGE, headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1.5)
    page.goto("https://github.com/Omifes/spb-route-reliability/actions",
              wait_until="domcontentloaded", timeout=45000)
    page.wait_for_timeout(4000)
    links = page.locator('a[href*="/actions/runs/"]')
    print("run links:", links.count())
    if links.count() > 0:
        href = links.first.get_attribute("href")
        print("first href:", href)
        page.goto(href, wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(5000)
        page.screenshot(path=str(OUT / "github-actions-run.png"))
        print("run title:", page.title())
    browser.close()
