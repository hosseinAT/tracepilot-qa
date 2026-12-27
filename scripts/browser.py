"""Check the self-contained example, the FastAPI UI and the mobile breakpoint."""

import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

from playwright.sync_api import expect, sync_playwright


def examine(browser, url, offline):
    page = browser.new_page(viewport={"width": 1440, "height": 975}, accept_downloads=True)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    if offline:
        page.context.set_offline(True)
    page.goto(url)
    by = page.locator
    expect(by("#code")).to_have_text("CAM-104", timeout=20000)
    expect(by(".snippet")).to_have_count(3)
    expect(by(".rank")).to_have_count(5)
    if offline:
        page.screenshot(path="runtime/overview.png", full_page=True)
    by(".snippet").last.click()
    expect(by("#loc")).to_contain_text("runbooks.md")
    if offline:
        by("#go").click()
    else:
        by("#q").fill("Welche Prüfung schlägt bei PLC-307 fehl?")
        by("#go").click()
    expect(by("#code")).to_have_text("PLC-307")
    with page.expect_download() as save:
        by("#export").click()
    report = save.value.path().read_text("utf-8")
    assert "250 ms" in report and "Trace-ID" in report
    by("#cases button").nth(6).click()
    expect(by("#state")).to_have_text("Rückfrage nötig")
    by("#cases button").last.click()
    expect(by("#state")).to_have_text("Kein Beleg")
    by("#stats").click()
    expect(by("#bars progress")).to_have_count(4)
    if offline:
        page.screenshot(path="runtime/quality.png", full_page=True)
    by("#group").select_option("development")
    expect(by("#definition")).to_contain_text("54 Fachfragen")
    page.set_viewport_size({"width": 390, "height": 845})
    assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
    by("#analysis").click()
    by("#cases button").first.click()
    expect(by("#code")).to_have_text("CAM-104")
    assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
    if offline:
        page.screenshot(path="runtime/mobile.png", full_page=True)
    assert not errors, errors
    page.close()
    print("Browser passed", "offline" if offline else "server")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM") or None)
        examine(browser, Path("runtime/TracePilot-Demo.html").resolve().as_uri(), True)
        if "--offline" not in sys.argv:
            proc = subprocess.Popen([sys.executable, "-m", "tracepilot", "serve", "--port", "18062"])
            try:
                url = "http://127.0.0.1:18062"
                for _ in range(100):
                    try:
                        with build_opener(ProxyHandler({})).open(url + "/readyz", timeout=2) as res:
                            if res.status == 200:
                                break
                    except OSError:
                        time.sleep(0.25)
                else:
                    raise TimeoutError("Service unavailable")
                examine(browser, url, False)
            finally:
                proc.terminate()
                proc.wait(timeout=20)
        browser.close()
