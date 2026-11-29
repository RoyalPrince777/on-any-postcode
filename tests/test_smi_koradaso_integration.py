"""Isolated cross-surface integration proof. No deployment certification."""
import pytest

from mission_control import oap_inference_gateway as gateway


def test_public_entry_and_private_auth_boundaries(anonymous_client):
    root = anonymous_client.get("/", follow_redirects=False)
    assert root.status_code == 302
    assert root.headers["Location"].endswith("/koradaso")
    for path in ("/koradaso", "/studio?source=koradaso"):
        response = anonymous_client.get(path)
        assert response.status_code == 200
        assert response.headers.get("Cache-Control") == "no-store"
        assert response.headers.get("X-Frame-Options") == "DENY"
    assert anonymous_client.get("/mission/ollama").status_code == 302
    assert anonymous_client.post("/mission/chat/stream", json={"message": "test"}).status_code == 401
    assert anonymous_client.get("/mission/smi/alliances/status").status_code == 401
    assert anonymous_client.post(
        "/studio/chat", json={"source": "koradaso", "message": "hello"}
    ).status_code == 403


def test_founder_chat_same_origin_and_csrf_gate(client):
    response = client.get("/mission/ollama")
    assert response.status_code == 200
    assert "no-store" in response.headers.get("Cache-Control", "")
    assert response.headers.get("X-Frame-Options") == "SAMEORIGIN"
    assert "frame-ancestors 'self'" in response.headers["Content-Security-Policy"]
    assert "alliancesUrl:" in response.get_data(as_text=True)
    assert client.post("/mission/chat/stream", json={"message": "test"}).status_code == 403


def test_koradaso_disallows_compatibility_fallback(monkeypatch):
    called = {"compatibility": 0}
    def offline(*_args, **_kwargs):
        raise RuntimeError("inference_unavailable")
    def compatibility(*_args, **_kwargs):
        called["compatibility"] += 1
        return "This is not first-party inference"
    monkeypatch.setattr(gateway, "_call_local_public", offline)
    monkeypatch.setattr(gateway, "_call_bridge_public", offline)
    monkeypatch.setattr(gateway, "FALLBACK_ENABLED", True)
    monkeypatch.setattr(gateway, "OFFLINE_ONLY", False)
    with pytest.raises(RuntimeError, match="first_party_inference_required"):
        gateway.generate_public(compatibility, "Test", first_party_only=True)
    assert called["compatibility"] == 0


def test_non_loopback_local_inference_denied(monkeypatch):
    monkeypatch.setattr(gateway, "LOCAL_ENABLED", True)
    monkeypatch.setattr(gateway, "LOCAL_MODEL", "smallsmi")
    monkeypatch.setattr(gateway, "LOCAL_URL", "http://192.168.1.100:11434/api/chat")
    assert gateway._local_endpoint_allowed() is False
    with pytest.raises(RuntimeError, match="local_inference_disabled"):
        gateway._call_local_public("Test", None, None, code_mode=False)


def test_server_enforces_first_party_regardless_of_client_source(client, csrf, monkeypatch):
    import app as app_module

    seen = []
    def fake_ask(message, *, rate_key, history=None, first_party_only=False):
        seen.append(first_party_only)
        return {
            "answer": "bounded",
            "brain": "SMI",
            "smi_surface": "public",
            "execution_authority": False,
            "first_party_only": first_party_only,
        }

    monkeypatch.setattr(app_module.public_studio_runtime, "ask", fake_ask)
    headers = {"X-OAP-CSRF": csrf["csrf_token"]}
    for route, source, should_be_first_party in (
        ("/koradaso/chat", "studio", True),
        ("/koradaso/chat", None, True),
        ("/studio/chat", "koradaso", True),
        ("/studio/chat", "studio", False),
    ):
        response = client.post(
            route,
            json={"message": "Hello", "source": source},
            headers=headers,
        )
        assert response.status_code == 200
        assert response.get_json()["first_party_only"] is should_be_first_party
        assert response.get_json()["execution_authority"] is False
        assert response.headers["Cache-Control"] == "no-store"
    assert seen == [True, True, True, False]


def test_koradaso_compass_posts_to_server_enforced_chat(client):
    page = client.get("/studio?source=koradaso").get_data(as_text=True)
    assert "fetch('/koradaso/chat',options)" in page
    assert "fetch('/studio/chat',options)" in page
    assert "source:koradasoMode?'koradaso':'studio'" in page


def test_smi_route_inventory_does_not_dispatch_or_certify():
    from flask import Flask

    from mission_control.views import _smi_route_inventory

    app = Flask(__name__, static_folder=None)
    def forbidden():
        raise AssertionError("Inventory must not dispatch handlers")
    app.add_url_rule("/koradaso", "browser", forbidden, methods=["GET"])
    app.add_url_rule("/koradaso", "browser_duplicate", forbidden, methods=["GET"])
    app.add_url_rule("/world", "world", forbidden, methods=["GET"])
    app.add_url_rule("/koradaso/chat", "chat", forbidden, methods=["POST"])
    with app.app_context():
        inventory = _smi_route_inventory()
    assert inventory["registered_route_methods"] == 3
    assert inventory["duplicate_route_methods"] == 1
    assert inventory["duplicates"][0]["endpoints"] == ["browser", "browser_duplicate"]
    routes = {row["name"]: row for row in inventory["routes"]}
    assert routes["KORADASO"]["registration"] == "review"
    assert routes["OAP World"]["registration"] == "registered"
    assert routes["Public SMI chat"]["method"] == "POST"
    assert routes["WWW Index"]["registration"] == "missing"
    assert all(row["runtime"] == "unknown" for row in routes.values())
    assert inventory["publication_authorised"] is False
    assert inventory["commander_runtime"] == "unknown"


def test_smi_route_inventory_denies_anonymous(anonymous_client):
    assert anonymous_client.get("/mission/smi", follow_redirects=False).status_code in (302, 401, 403, 404)
    assert anonymous_client.get("/mission/smi/status").status_code in (401, 403, 404)


def test_smi_route_inventory_is_founder_only(client):
    page = client.get("/mission/smi")
    assert page.status_code == 200
    assert "no-store" in page.headers.get("Cache-Control", "")
    html = page.get_data(as_text=True)
    assert 'id="smi-route-inventory"' in html
    assert "Publication locked" in html
    assert "Registration only; runtime unknown" in html


def test_local_private_rejects_remote_and_forwarded_peers(client, monkeypatch):
    monkeypatch.setenv("OAP_SURFACE_ROLE", "local-private")
    monkeypatch.setenv("OAP_PUBLIC_ISOLATION", "false")
    monkeypatch.setenv("OAP_SMI_GATEWAY_SECRET", "a" * 32)
    assert client.get("/mission/smi").status_code == 200
    for extra in (
        {"environ_overrides": {"REMOTE_ADDR": "192.0.2.5"}},
        {"base_url": "http://untrusted.example"},
        {"headers": {"X-Forwarded-For": "127.0.0.1"}},
        {"headers": {"X-Forwarded-Host": "localhost"}},
        {"headers": {"Forwarded": "for=127.0.0.1"}},
        {"headers": {"X-OAP-Client-IP": "127.0.0.1"}},
        {"headers": {"X-OAP-SMI-Gateway": "a" * 32, "X-OAP-Client-IP": "127.0.0.1"},
         "environ_overrides": {"REMOTE_ADDR": "192.0.2.5"}},
    ):
        response = client.get("/mission/smi", **extra)
        assert response.status_code == 404
        assert response.headers["Cache-Control"] == "no-store"
        assert "Location" not in response.headers
    monkeypatch.setenv("OAP_PUBLIC_ISOLATION", "true")
    assert client.get("/mission/smi").status_code == 404


def test_local_private_preserves_founder_authentication(anonymous_client, monkeypatch):
    monkeypatch.setenv("OAP_SURFACE_ROLE", "local-private")
    monkeypatch.setenv("OAP_PUBLIC_ISOLATION", "false")
    assert anonymous_client.get("/mission/smi").status_code == 302
    assert anonymous_client.get("/mission/smi/status").status_code == 401


def test_local_private_configuration_is_not_network_certification(monkeypatch):
    from mission_control import surface_security

    monkeypatch.setenv("OAP_SURFACE_ROLE", "local-private")
    monkeypatch.setenv("OAP_PUBLIC_ISOLATION", "false")
    result = surface_security.isolation_status()
    assert result["local_peer_policy_configured"] is True
    assert result["gateway_bypass_enabled"] is False
    assert result["network_isolation"] == "unknown"
    assert result["publication_authorised"] is False


def test_boundary_denial_observation_counts_real_requests_without_identity(client, monkeypatch, caplog):
    from mission_control import surface_security

    monkeypatch.setenv("OAP_SURFACE_ROLE", "local-private")
    monkeypatch.setenv("OAP_PUBLIC_ISOLATION", "false")
    with client.application.app_context():
        counts = client.application.extensions["oap_surface_denials"]["counts"]
        monkeypatch.setitem(counts, "local_peer_or_identity", 0)
        before = surface_security.isolation_status()["observed_denials"]["counts"]
    for _ in range(3):
        response = client.get(
            "/mission/smi?private_marker=never_log_this",
            environ_overrides={"REMOTE_ADDR": "192.0.2.45"},
        )
        assert response.status_code == 404
    with client.application.app_context():
        after = surface_security.isolation_status()["observed_denials"]
    assert after["scope"] == "current_process_since_start"
    assert after["counts"]["local_peer_or_identity"] == before["local_peer_or_identity"] + 3
    messages = [record.getMessage() for record in caplog.records
                if "oap_security_boundary_denial" in record.getMessage()]
    assert messages
    assert all("never_log_this" not in message and "192.0.2.45" not in message for message in messages)
    page = client.get("/mission/smi")
    assert page.status_code == 200
    assert "Observed request denials" in page.get_data(as_text=True)


def test_canonical_security_and_organism_controls_show_unknown_without_receipt(client, monkeypatch):
    from mission_control import organism, organism_runtime

    monkeypatch.setattr(organism_runtime, "latest_health_receipt", lambda: {
        "observed": None, "system_observations": {},
    })
    response = client.get("/mission/smi")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert html.count('id="smi-cyber-security"') == 1
    assert html.count('id="smi-full-organism"') == 1
    assert "13 canonical systems" in html
    assert "Organism health receipt: unknown" in html
    for system in organism.ORGANISM_SYSTEMS:
        assert system["name"] in html
    assert "Observed does not mean independently verified" in html
    assert "Publication locked" in html


def test_organism_evidence_does_not_promote_other_systems(client, monkeypatch):
    from mission_control import organism_runtime

    monkeypatch.setattr(organism_runtime, "latest_health_receipt", lambda: {
        "observed": True, "receipt_id": "receipt-example",
        "created_at": "2026-11-29T12:00:00Z", "current_worker_revision": "example",
        "system_observations": {"oasis": ["worker_heartbeat", True]},
    })
    html = client.get("/mission/smi").get_data(as_text=True)
    assert "receipt-example" in html
    assert '<b class="observed">Observed</b>' in html
    assert html.count('<b class="unknown">Unknown</b>') == 12
    assert "Independent certification outstanding" in html


def test_cyber_capability_review_preserves_all_49_without_false_green(client, monkeypatch):
    from mission_control import surface_security

    monkeypatch.setenv("OAP_SURFACE_ROLE", "local-private")
    monkeypatch.setenv("OAP_PUBLIC_ISOLATION", "false")
    review = surface_security.capability_review()
    assert review["total"] == 49
    assert len(review["divisions"]) == 7
    assert all(len(division["capabilities"]) == 7 for division in review["divisions"])
    entries = [entry for division in review["divisions"] for entry in division["capabilities"]]
    assert len({entry["name"] for entry in entries}) == 49
    assert not any(entry["independently_verified"] for entry in entries)
    assert review["publication_authorised"] is False
    by_name = {entry["name"]: entry for entry in entries}
    assert by_name["Packet firewall"]["state"] == "blocked"
    assert by_name["Native VPN"]["state"] == "blocked"
    assert by_name["Intrusion detection"]["state"] == "unknown"
    assert "configured" in by_name["Local-only SMI access"]["evidence"]

    html = client.get("/mission/smi").get_data(as_text=True)
    assert html.count('class="cyber-division"') == 7
    assert "49 capabilities" in html
    assert "0 independently verified" in html
    for entry in entries:
        assert entry["name"] in html or entry["name"].replace("&", "&amp;") in html

    assert "Secret exposure detection" in html
    redacted = surface_security.capability_review(redacted_api=True)
    labels = {
        entry["name"] for division in redacted["divisions"]
        for entry in division["capabilities"]
    }
    assert len(labels) == 49
    assert "Credential exposure detection" in labels
    assert "Secret exposure detection" not in labels

    monkeypatch.delenv("OAP_SURFACE_ROLE", raising=False)
    legacy = surface_security.capability_review()
    assert "not active" in legacy["divisions"][0]["capabilities"][0]["evidence"]
