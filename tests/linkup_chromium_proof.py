"""Real Chromium client acceptance with isolated HTTP response fixtures."""
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def main():
    source = Path("static/linkup_messages.js").read_text(encoding="utf-8")
    requests = []
    outcome = [503]
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        def respond(route):
            path = route.request.url
            if path == "http://localhost/":
                route.fulfill(content_type="text/html", body="""<meta name="oap-csrf-token" content="fixture-token">
                <section data-linkup-panel="peer"><div class="linkup-messages"></div>
                <form data-oap-link-composer><input name="recipient_id" value="peer">
                <textarea name="body"></textarea><button type="submit">Send</button></form></section>""")
            elif path.endswith("/status"):
                route.fulfill(json={"ready": True, "first_party": True, "idempotent_send": True, "stable_cursor": True})
            elif route.request.method == "POST":
                assert route.request.headers["x-oap-csrf"] == "fixture-token"
                requests.append(route.request.post_data_json)
                route.fulfill(status=outcome[0], json={"state": "landed", "message_id": "receipt"} if outcome[0] == 201 else {})
            else:
                route.fulfill(json={"messages": []})
        page.route("http://localhost/**", respond)
        page.goto("http://localhost/")
        page.add_script_tag(content=source)
        status = page.locator("[data-oap-composer-status]")
        expect(status).to_contain_text("Landing")
        draft = page.locator("textarea")
        send = page.get_by_role("button", name="Send")
        draft.fill("<img src=x onerror=alert(1)>")
        send.click()
        expect(status).to_contain_text("Safe retry queued")
        outcome[0] = 201
        page.get_by_role("button", name="Retry").click()
        expect(page.locator("[data-link-message-id]")).to_have_count(1)
        expect(page.locator("[data-link-message-id] p")).to_have_text("<img src=x onerror=alert(1)>")
        expect(page.locator(".linkup-messages img")).to_have_count(0)
        assert requests[0]["client_message_id"] == requests[1]["client_message_id"]
        outcome[0] = 401
        draft.fill("expired")
        send.click()
        expect(status).to_contain_text("Session or permission changed")
        send.click()
        expect(status).to_contain_text("Messaging unavailable")
        assert len(requests) == 3
        browser.close()
    print("Chromium client recovery, literal rendering, CSRF header and expired-session checks passed")


if __name__ == "__main__":
    main()
