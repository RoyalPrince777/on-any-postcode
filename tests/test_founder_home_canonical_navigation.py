from html.parser import HTMLParser

from flask import url_for

from app import app


class _HomeLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.forms = []
        self.csrf = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "a":
            self.links.append(values.get("href"))
        elif tag == "form":
            self.forms.append((values.get("method"), values.get("action")))
        elif tag == "input" and values.get("name") == "csrf_token":
            self.csrf.append(values.get("value"))


def test_founder_home_unique_existing_doors_and_profile_recovery():
    with app.test_request_context("/my-world"):
        expected = [
            "/",
            url_for("mission_control.ollama_chat_dashboard"),
            url_for("mission_control.war_room_dashboard"),
            "/oap-map",
            "/sell",
            "/pay/bank",
            url_for("my_world_workspace", workspace_id="identity"),
            url_for("mission_control.infrastructure_dashboard"),
            url_for("my_world_workspace", workspace_id="hrm-memory"),
            url_for("mission_control.judgement_dashboard"),
        ]
        for unavailable in (False, True):
            page = app.jinja_env.get_template("my_world.html").render(
                profile={"nickname": "Founder"},
                auth_user={"name": "Founder"},
                private_store_unavailable=unavailable,
                oap_csrf_token="test-csrf",
            )
            parsed = _HomeLinks()
            parsed.feed(page)
            assert parsed.links == expected
            assert len(parsed.links) == len(set(parsed.links))
            forms = [("post", url_for("auth_sign_out"))]
            if not unavailable:
                forms.insert(0, ("post", url_for("myworld")))
            assert parsed.forms == forms
            assert parsed.csrf == ["test-csrf"] * len(forms)


def test_founder_home_navigation_does_not_leak_to_anonymous_client(anonymous_client):
    response = anonymous_client.get("/my-world", follow_redirects=False)
    assert response.status_code in (302, 303, 401, 403)
    page = response.get_data(as_text=True)
    assert 'aria-label="Founder Home doors"' not in page
