def _text(path: str) -> str:
    with open(path, encoding="utf-8") as handle:
        return handle.read()


def test_mission_control_prioritises_real_booking_and_private_controls():
    page = _text("mission_control/templates/mission.html")
    booking = page.index("travel_supply.founder_dashboard")
    chat = page.index("mission_control.ollama_chat_dashboard")
    war_room = page.index("mission_control.war_room_dashboard")
    a7 = page.index("smi_proof_gate.a7_dashboard")
    assert booking < chat < war_room < a7
    assert "A7 Certification" in page
    assert "A7 remains locked until every proof is real" in page
    assert "isac_spatial.dashboard" in page
    assert "provider_fabric.alignment_dashboard" in page
    assert "mission_control.judgement_dashboard" in page
    assert "mission_control.infrastructure_dashboard" in page
    assert "humanitarian_tracker.dashboard" in page
    assert "the_link_dashboard" not in page
    assert "No operational controls are enabled" not in page
    assert "https://onanypostcode.global/" in page


def test_a7_certification_screen_is_proof_only_not_activation():
    page = _text("mission_control/templates/smi_a7.html")
    assert "A7 Certification" in page
    assert "A7 is not enabled here" in page
    assert "Emergency Halt Proof" in page
    assert "Record reviewed proof reference" in page
    assert "External" in page
    assert "SHA-256" in page
    assert "enable A7" not in page.lower()
    assert "turn on A7" not in page.lower()
    assert "execution authority automatically" in page


def test_my_world_is_founder_home_with_seven_domains_and_two_intelligence_entries():
    page = _text("templates/my_world.html")
    assert "Your 12 private workspaces" not in page
    assert "for workspace in workspaces" not in page
    assert "👑 Founder Home" in page
    assert 'aria-label="Founder Home doors"' in page
    for label in ("SMI", "War Room", "World", "Business", "Money", "People", "Systems", "Evidence", "Final"):
        assert f"<strong>{label}</strong>" in page
    assert page.count('<a class="door"') == 8
    assert page.count('<a class="door final"') == 1
    assert 'href="/oap-map"' in page
    assert 'href="/sell"' in page
    assert 'href="/pay/bank"' in page
    assert "workspace_id='identity'" in page
    assert "mission_control.infrastructure_dashboard" in page
    assert "workspace_id='hrm-memory'" in page
    assert "mission_control.judgement_dashboard" in page
    assert "mission_control.ollama_chat_dashboard" in page
    assert "mission_control.war_room_dashboard" in page
    assert "auth_sign_out" in page
    assert "method=\"post\"" in page


def test_infrastructure_menu_uses_private_working_routes():
    page = _text("mission_control/templates/mission_control/infrastructure.html")
    assert page.count("{% include '_command_nav.html' %}") == 1
    assert 'class="infra-nav"' not in page
    assert "Open Judgement Gate" in page
    page = _text("mission_control/templates/_command_nav.html")
    assert "travel_supply.founder_dashboard" in page
    assert "mission_control.ollama_chat_dashboard" in page
    assert "mission_control.war_room_dashboard" in page
    assert "isac_spatial.dashboard" in page
    assert "provider_fabric.alignment_dashboard" in page
    assert "mission_control.judgement_dashboard" in page
    assert "the_link_dashboard" not in page
    assert "https://onanypostcode.global/" in page


def test_isac_is_part_of_the_private_command_surface():
    page = _text("mission_control/templates/isac_spatial.html")
    assert "_command_nav.html" in page
    assert "Matrix RF spatial dashboard" in page
    assert "Software live · physical radio evidence fail-closed" in page
    assert "No biometric identity" in page
    assert "Human Authority remains final" in page


def test_alignment_dashboard_keeps_single_brain_and_seven_world_truth():
    page = _text("mission_control/templates/alignment_sovereignty.html")
    assert "SMI brain" in page
    assert "1 · SINGLE" in page
    assert "No 8th World" in page
    assert "Provider authority" in page
    assert "0 · NONE" in page
    assert "A4 / A5" in page
    assert "LOCKED" in page
    assert "No fake sovereignty claim" in page
    assert "Human Authority final" in page


def test_alignment_route_is_founder_only_and_renders(client):
    response = client.get("/mission/alignment")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "Alignment &amp; Sovereignty" in page or "Alignment & Sovereignty" in page
    assert "26" in page
    assert "78" in page
    assert "7" in page


def test_sovereignty_deck_does_not_fake_execution_controls():
    page = _text("mission_control/templates/mission.html")
    assert "Default deny" in page
    assert "Human Authority" in page
    assert "this UI does not fake a toggle" in page
    assert "dashboard click never silently deploys" in page



def test_founder_home_buttons_do_not_404(client):
    response = client.get("/my-world")
    assert response.status_code == 200

    for path in (
        "/",
        "/oap-map",
        "/the-spot/market",
        "/sell",
        "/orders",
        "/basket",
        "/pay/bank",
        "/my-world/identity",
        "/my-world/hrm-memory",
        "/mission/infrastructure",
        "/mission/judgement",
        "/mission/ollama",
        "/mission/war-room",
    ):
        result = client.get(path, follow_redirects=False)
        assert result.status_code != 404, path
        assert result.status_code != 405, path


def test_mission_command_deck_has_unique_destinations(client):
    from html.parser import HTMLParser

    class Links(HTMLParser):
        def __init__(self):
            super().__init__()
            self.destinations = []

        def handle_starttag(self, tag, attrs):
            attributes = dict(attrs)
            if tag == "a" and "command" in attributes.get("class", "").split():
                self.destinations.append(attributes["href"])

    response = client.get("/mission")
    assert response.status_code == 200
    links = Links()
    links.feed(response.get_data(as_text=True))
    assert len(links.destinations) == 15
    assert len(set(links.destinations)) == len(links.destinations)


def test_infrastructure_shared_navigation_has_unique_destinations(client):
    from html.parser import HTMLParser

    class Navigation(HTMLParser):
        def __init__(self):
            super().__init__()
            self.active = False
            self.destinations = []

        def handle_starttag(self, tag, attrs):
            attributes = dict(attrs)
            if tag == "nav":
                self.active = attributes.get("aria-label") == "OAP private command applications"
            if tag == "a" and self.active:
                self.destinations.append(attributes["href"])

        def handle_endtag(self, tag):
            if tag == "nav":
                self.active = False

    response = client.get("/mission/infrastructure")
    assert response.status_code == 200
    navigation = Navigation()
    navigation.feed(response.get_data(as_text=True))
    assert len(navigation.destinations) == 16
    assert len(set(navigation.destinations)) == 16


def test_isac_app_uses_shared_spatial_navigation():
    page = _text("mission_control/templates/isac_app.html")
    shared = _text("mission_control/templates/_command_nav.html")
    assert page.count("{% include '_command_nav.html' %}") == 1
    assert "url_for('isac_spatial.dashboard')" not in page
    assert shared.count("url_for('isac_spatial.dashboard')") == 1
    assert "url_for('isac_spatial.spatial_presence_dashboard')" in page
    for control in ("refresh", "proof", "seed", "guardian", "calibration",
                    "events", "brief", "green-gate", "claims-lock"):
        assert f'id="{control}"' in page
