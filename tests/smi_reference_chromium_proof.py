"""Render real application routes with isolated test authentication, not production proof."""
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright
from smi_chromium_recovery_proof import (
    AUTH_COOKIE,
    AUTH_VALUE,
    _prepare_app,
    _session_cookies,
    app_module,
)
from werkzeug.serving import make_server


def check_status_navigation(page, base):
    dimensions = page.locator(".smi21-panel")
    rows = dimensions.get_by_role("listitem")
    assert rows.count() == 21, "expected all 21 health readings"
    assert len(set(rows.locator(".smi21-name").all_text_contents())) == 21
    assert rows.locator(".smi21-state").count() == 21
    assert dimensions.get_by_role("link").count() == 1
    assert page.locator(".intel-list li strong").all_text_contents() == [
        "SMI Character", "Movement Intelligence", "Learning Intelligence", "War Room",
    ]
    assert page.locator(".smi21-grid, .intel-list").locator(
        "a, button, [tabindex]"
    ).count() == 0, "status readings should add no keyboard stops"
    dimensions.get_by_role("link", name="All Intelligence", exact=True).click()
    assert page.url == base + "/mission/intelligence"
    assert page.get_by_role("heading", level=1, name="All Intelligence").is_visible()


def main():
    _prepare_app()
    session_name, session_value = _session_cookies()
    output = Path("visual-proof")
    output.mkdir(exist_ok=True)
    server = make_server("127.0.0.1", 0, app_module.app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    failures = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            for label, width, height in (("desktop", 1440, 1000), ("mobile", 360, 800)):
                for name, route in (("smi", "/mission/smi"), ("koradaso", "/koradaso")):
                    context = browser.new_context(viewport={"width": width, "height": height})
                    if name == "smi":
                        context.add_cookies([
                            {"name": AUTH_COOKIE, "value": AUTH_VALUE, "url": base},
                            {"name": session_name, "value": session_value, "url": base},
                        ])
                    page = context.new_page()
                    response = page.goto(base + route, wait_until="load")
                    page.screenshot(path=str(output / f"{name}-{label}.png"), full_page=True)
                    try:
                        assert response is not None and response.status == 200
                        assert page.url == base + route, page.url
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "horizontal overflow"
                        if name == "smi":
                            assert page.locator(".portrait img").evaluate(
                                "el => el.complete && el.naturalWidth > 0"
                            ), "character artwork failed to load"
                            assert page.locator(".artwork-note").is_visible()
                            assert "not live evidence" in page.locator(".artwork-note").inner_text()
                            assert page.locator(".portrait").evaluate("el => el.clientWidth >= 250")
                            talk = page.locator(".rail nav").first.get_by_role("link", name="Talk to SMI", exact=True)
                            assert talk.is_visible(), "canonical conversation control missing"
                            assert talk.get_attribute("href") == "/mission/ollama"
                            assert page.locator(".primary-actions a").count() == 0, "duplicate conversation control"
                            talk.click()
                            assert page.url == base + "/mission/ollama"
                            page.go_back(wait_until="load")
                            assert page.url == base + route
                            assert page.locator(".rail nav").first.is_visible()
                            assert page.locator(".portrait").get_attribute("href") == "/mission/ollama"
                            page.locator(".world-menu summary").click()
                            assert page.locator(".world-menu nav a").count() == 10
                            assert page.locator(".world-menu a[href='/the-spot/market']").is_visible()
                            page.locator(".world-menu summary").click()
                            if label == "desktop":
                                assert page.locator(".rail nav a").first.evaluate(
                                    "el => getComputedStyle(el).display === 'flex'"
                                ), "desktop rail alignment"
                            check_status_navigation(page, base)
                        else:
                            assert page.locator(".grid .tile").count() == 7
                            assert page.locator("#address").is_visible()
                            assert page.locator(".original-logo").evaluate(
                                "el => el.complete && el.naturalWidth > 0"
                            ), "original KORADASO logo failed to load"
                            page.locator("#browser-settings summary").click()
                            page.locator("#address").fill("/world")
                            page.locator("#bookmark-add").click()
                            assert page.locator(".bookmark-saved a").get_attribute("href") == "/world"
                            page.reload(wait_until="load")
                            page.locator("#browser-settings summary").click()
                            assert page.locator(".bookmark-saved a").get_attribute("href") == "/world"
                            page.locator(".bookmark-remove").click()
                            assert page.locator(".bookmark-saved").count() == 0
                            page.locator("#address").fill("/mission/smi")
                            page.locator("#bookmark-add").click()
                            assert page.locator(".bookmark-saved").count() == 0
                            page.locator("#drawer-close").click()
                            assert not page.locator("#browser-settings").evaluate("el => el.open")
                    except AssertionError as exc:
                        failures.append(f"{name}-{label}: {exc}")
                    finally:
                        context.close()
            browser.close()
    finally:
        server.shutdown()
        thread.join(timeout=2)
    assert not failures, failures
    print("Four isolated route viewport checks passed; physical device and visual reference match not certified.")


if __name__ == "__main__":
    main()
