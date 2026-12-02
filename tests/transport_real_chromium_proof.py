"""Real Chromium proof for OAP Global Transport software surfaces.

This proves the public transport front door, Rider, Driver and My Transport
dashboard navigation in an actual Chromium browser against the real Flask app.
It does not claim external operator feeds, real dispatch, ticket issuance,
money movement, or physical vehicle control.
"""
from __future__ import annotations

import os
import sys
import threading
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

import app as app_module

BASE = "http://127.0.0.1:8774"

DASHBOARDS = {
    "/transport/ride/rider": (
        "Request Journey", "Current Journey", "My Journeys", "Find Match",
        "My Matches", "OAP Pay", "Guardian",
    ),
    "/transport/ride/driver": (
        "Go Active / Quiet", "Current Journey", "Incoming Journey",
        "Accept Journey", "My Drive", "Earnings", "Journey History", "Guardian",
    ),
    "/transport/my": (
        "Rider", "Driver", "Current Journey", "My Journeys",
        "My Drive", "Payments", "Guardian",
    ),
}


def assert_layout(page):
    assert page.evaluate(
        "() => document.documentElement.scrollWidth <= window.innerWidth + 2"
    ), "Transport surface has horizontal overflow"


def assert_seven_door_alignment(page, viewport):
    """Exercise actual Chromium layout, focus and routes instead of CSS-only claims."""
    cards = page.locator('nav[aria-label="Global Transport main menu"] a.card')
    assert cards.count() == 7, "Seven main doors must remain visible"
    bounds = [cards.nth(i).bounding_box() for i in range(7)]
    assert all(box is not None for box in bounds), "Hidden transport door"
    for i, box in enumerate(bounds):
        assert box["width"] >= 120, (i, box)
        assert box["height"] >= 44, (i, box)
        assert box["x"] >= 0
        assert box["x"] + box["width"] <= viewport["width"] + 2
    if viewport["width"] > 320:
        for left, right in ((0, 1), (2, 3), (4, 5)):
            a, b = bounds[left], bounds[right]
            assert abs(a["y"] - b["y"]) <= 2, (left, right, bounds)
            assert abs(a["height"] - b["height"]) <= 2, (left, right, bounds)
            assert b["x"] > a["x"] + a["width"], (left, right, bounds)
        assert bounds[6]["y"] > bounds[4]["y"], "Control Center must follow last pair"
        assert bounds[6]["width"] > bounds[0]["width"], "Last door spans remaining row"
    links = [cards.nth(i).get_attribute("href") for i in range(7)]
    assert len(set(links)) == 7, "Duplicate door routes"
    for href in links:
        assert href and href.startswith("/")
        assert_navigation_target(page.context, href)
    cards.nth(0).focus()
    assert cards.nth(0).evaluate("(el) => document.activeElement === el")


def assert_navigation_target(context, href: str):
    target = urlsplit(href)
    path = target.path or "/"
    response = context.request.get(BASE + path, max_redirects=0)
    assert response.status != 404, f"Button target missing: {href}"
    assert response.status < 500, f"Button target server failure: {href} -> {response.status}"


def prove_transport(browser, viewport):
    context = browser.new_context(viewport=viewport)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    response = page.goto(BASE + "/transport", wait_until="domcontentloaded")
    assert response is not None and response.status == 200
    expect(page.locator("h1")).to_have_text("Global Transport")
    expect(page.locator('link[rel="manifest"]')).to_have_attribute(
        "href", "/transport/manifest.webmanifest"
    )
    expect(page.locator("[data-oap-install-status]")).to_be_visible()
    assert_layout(page)
    assert_seven_door_alignment(page, viewport)
    for submenu in ("/transport/guardian", "/transport/operators", "/transport/control-center"):
        result = page.goto(BASE + submenu, wait_until="domcontentloaded")
        assert result is not None and result.status == 200
        assert_layout(page)
        items = page.locator('section.grid a.card')
        assert items.count() == (2 if submenu == "/transport/operators" else 3), submenu
        if submenu == "/transport/operators":
            assert page.locator('a[href="/transport/operators/subscriptions"]').count() == 0
        for i in range(items.count()):
            rect = items.nth(i).bounding_box()
            assert rect and rect["height"] >= 44 and rect["width"] >= 120, (submenu, i, rect)
            href = items.nth(i).get_attribute("href")
            assert href and href.startswith("/"), (submenu, i, href)

    page.goto(BASE + "/transport/operators", wait_until="domcontentloaded")
    page.locator('a[href="/transport/shared-bikes"]').click()
    expect(page.locator("h1")).to_have_text("Shared bikes · Mitcham")
    expect(page.get_by_text("Booking and payment take place with the operator", exact=False)).to_be_visible()
    assert_layout(page)
    expect(page.get_by_role("link", name="Refresh availability")).to_be_visible()
    assert page.locator("form").count() == 0

    # Human-facing Control Center must not dump JSON or hide an unknown gate.
    for route, title in (
        ("/transport/control-center/capabilities", "Capabilities"),
        ("/transport/control-center/status", "Transport Status"),
    ):
        result = page.goto(BASE + route, wait_until="domcontentloaded")
        assert result is not None and result.status == 200, route
        assert_layout(page)
        expect(page.locator("h1")).to_have_text(title)
        expect(page.locator('a.back[href="/transport/control-center"]')).to_be_visible()
    gate_state = page.locator('section[aria-label="Execution gate status"]').inner_text()
    assert "Unknown · blocked" in gate_state or "Not authorised" in gate_state, gate_state
    assert "Guardian, HRM and Founder Final remain in force." in page.locator("main").inner_text()

    api = page.evaluate(
        """async () => {
          const [status, caps, readiness] = await Promise.all([
            fetch('/transport/status').then(r => r.json()),
            fetch('/transport/capabilities').then(r => r.json()),
            fetch('/transport/execution-readiness').then(r => r.json()),
          ]);
          return {status, caps, readiness};
        }"""
    )
    assert api["status"]["software_surface_install_ready"] is True
    assert api["caps"]["capability_count"] == 21
    assert api["readiness"]["software_execution_layer_ready"] is True
    assert api["readiness"]["live_execution_authorised"] is False

    for route, labels in DASHBOARDS.items():
        response = page.goto(BASE + route, wait_until="domcontentloaded")
        assert response is not None and response.status == 200, route
        assert_layout(page)
        for label in labels:
            link = page.get_by_role("link", name=label, exact=True)
            expect(link).to_be_visible()
            href = link.get_attribute("href")
            assert href and href.startswith("/"), (route, label, href)
            assert_navigation_target(context, href)

    # Check only the newly added Rider/Driver install surfaces in this existing
    # real-browser run; standalone installation on a physical phone is separate.
    for role in ("rider", "driver"):
        route = f"/transport/ride/{role}"
        page.goto(BASE + route, wait_until="domcontentloaded")
        expect(page.locator('link[rel="manifest"]')).to_have_attribute(
            "href", f"{route}/manifest.webmanifest"
        )
        assert page.locator("button[data-oap-install]").count() == 1
        assert page.locator('script[src="/assets/oap-os.js"]').count() == 1
        assert_layout(page)
        tiles = page.locator("section.grid a.btn")
        for index in range(tiles.count()):
            bounds = tiles.nth(index).bounding_box()
            assert bounds and bounds["width"] >= 120 and bounds["height"] >= 44
        manifest_result = context.request.get(BASE + f"{route}/manifest.webmanifest")
        assert manifest_result.status == 200
        manifest = manifest_result.json()
        assert manifest["id"] == route
        assert manifest["start_url"].split("?", 1)[0] == route

    # Real phone-width Ride controls: OAP Ride, E-Bike and own-car Drive are
    # selections, not three duplicate applications or fake live operator quotes.
    result = page.goto(BASE + "/transport/ride", wait_until="domcontentloaded")
    assert result is not None and result.status == 200
    assert_layout(page)
    expect(page.locator("#ride-map")).to_be_visible()
    expect(page.locator("#ride-pickup")).to_be_visible()
    expect(page.locator("#ride-destination")).to_be_visible()
    expect(page.get_by_text("Price unavailable", exact=True)).to_be_visible()
    mode_buttons = page.locator('nav[aria-label="Transport mode"] button')
    expect(mode_buttons).to_have_count(3)
    page.locator('button[data-mode="ebike"]').click()
    expect(page.locator('button[data-mode="ebike"]')).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#ride-action")).to_have_text("Continue to E-Bike request")
    page.locator('button[data-mode="drive"]').click()
    expect(page.locator("#ride-action")).to_have_text("Plan drive")
    expect(page.locator("#ride-fare")).to_contain_text("No fare")
    page.locator('button[data-mode="ride"]').click()
    expect(page.locator("#ride-action")).to_have_text("Continue to booking")
    assert_layout(page)

    # Existing first-party map in phone AND landscape car browser layouts.
    result = page.goto(BASE + "/oap-map?view=car", wait_until="domcontentloaded")
    assert result is not None and result.status == 200
    expect(page.locator('body[data-car-view="true"]')).to_have_count(1)
    expect(page.locator("#oap-car-gps")).to_be_visible()
    expect(page.locator("#oap-gps-speed")).to_have_text("—")
    expect(page.locator("#oap-gps-status")).to_contain_text("GPS off")
    assert_layout(page)
    # No autoplay voice, fake vehicle speed, or external map SDK.
    assert page.locator('script[src*="mapbox"]').count() == 0
    assert page.locator('script[src*="google"]').count() == 0

    # Explicitly prove the direct Global Transport ride aliases exist and redirect
    # to their durable Movement owners instead of dead-ending.
    aliases = (
        ("/transport/ride/request", "/movement/bookings"),
        ("/transport/ride/driver/availability", "/movement/availability"),
    )
    for source, expected in aliases:
        result = context.request.post(BASE + source, max_redirects=0)
        assert result.status == 307, (source, result.status)
        assert result.headers["location"].endswith(expected), result.headers

    # Real browser network-loss proof. Pre-cached public menu survives a lost server,
    # but no private journey, payment or operational route is cached.
    page.goto(BASE + "/transport", wait_until="load")
    page.evaluate("() => navigator.serviceWorker.ready")
    page.wait_for_function("() => !!navigator.serviceWorker.controller")
    context.set_offline(True)
    offline = page.goto(BASE + "/transport", wait_until="domcontentloaded")
    assert offline is not None and offline.status == 200
    expect(page.locator("h1")).to_have_text("Global Transport")
    expect(page.get_by_text("Offline shell only", exact=False)).to_be_visible()
    assert page.locator(".tile").count() == 7
    expect(page.get_by_text("Unknown · blocked", exact=False)).to_be_visible()
    assert page.locator("form").count() == 0
    assert_layout(page)
    gated = page.goto(BASE + "/transport/ride/current", wait_until="domcontentloaded")
    assert gated is not None and gated.status == 200
    expect(page.get_by_text("No actions are queued or executed offline.", exact=False)).to_be_visible()
    context.set_offline(False)
    restored = page.goto(BASE + "/transport", wait_until="domcontentloaded")
    assert restored is not None and restored.status == 200
    expect(page.locator('nav[aria-label="Global Transport main menu"] .card')).to_have_count(7)

    assert not errors, errors
    context.close()


def main():
    os.environ.setdefault("OAP_AUTH_REQUIRED", "false")
    app_module.app.config.update(
        TESTING=True,
        SECRET_KEY="transport-browser-ci",
        SESSION_COOKIE_SECURE=False,
    )
    server = make_server("127.0.0.1", 8774, app_module.app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            prove_transport(browser, {"width": 320, "height": 750})
            prove_transport(browser, {"width": 393, "height": 852})
            prove_transport(browser, {"width": 768, "height": 900})
            prove_transport(browser, {"width": 1280, "height": 800})
            browser.close()
    finally:
        server.shutdown()
        thread.join(timeout=3)
    print("TRANSPORT_REAL_CHROMIUM_PASS")


if __name__ == "__main__":
    main()
