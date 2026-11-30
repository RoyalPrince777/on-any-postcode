from __future__ import annotations

from mission_control import smi_command_dashboard


def test_smi_command_dashboard_composes_canonical_sources():
    command = smi_command_dashboard.status()

    assert command["component"] == "SMI Founder Command Dashboard"
    assert command["brain"]["count"] == 1
    assert command["brain"]["regions"] == 14
    assert command["brain"]["lenses"] == 28
    assert command["intelligence"]["worlds"] == 7
    assert command["intelligence"]["agents"] == 78
    assert command["bank"]["software_controls_present"] is True
    assert command["bank"]["account_engine_present"] is True
    assert command["bank"]["single_pay_gateway"] is True
    assert command["bank"]["rights_record_required"] is True
    assert command["bank"]["orchestrator_present"] is True
    assert command["bank"]["direct_authorisation_bypass_allowed"] is False
    assert command["bank"]["regulated_execution_enabled"] is False
    assert command["bank"]["operational_bank"] is False
    assert command["bank"]["licence_verified"] is False
    assert command["bank"]["money_movement"] is False
    unlock = command["bank"]["regulated_unlock"]
    assert unlock["total"] == 8
    assert unlock["unlocked_count"] >= 0
    assert set(unlock["capabilities"]) == {
        "accept_deposits",
        "bank_accounts",
        "cash_out",
        "execute_payments",
        "foreign_exchange",
        "hold_customer_funds",
        "issue_payment_cards",
        "issue_redeemable_sika",
    }
    assert command["risk_router"]["routes"] == (
        "DIRECT_ANSWER",
        "PREPARE",
        "CONFIRM",
        "GOVERNANCE",
        "BLOCK",
    )
    assert command["execution_granted"] is False
    assert command["approval_granted"] is False
    assert command["human_authority_final"] is True


def test_smi_command_dashboard_route_is_read_only(client):
    response = client.get("/mission/smi")
    page = response.get_data(as_text=True)

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert "SMI Home" in page
    assert "Sovereign Megaverse Intelligence" in page
    assert "Your intelligence, visible without the noise." in page
    assert "Mission to 100" in page
    assert "Essential controls" in page
    assert "Movement Intelligence" in page
    assert "Learning Intelligence" in page
    assert "War Room" in page
    assert "Human Authority final" in page
    assert "Telecom truth review" not in page
    assert ">Graphs<" not in page
    assert ">Monitors<" not in page
    assert 'method="post"' not in page.lower()
    assert client.post("/mission/smi").status_code == 405


def test_smi_command_dashboard_status_is_redacted_read_only(client):
    response = client.get("/mission/smi/status")
    payload = response.get_json()
    serialized = response.get_data(as_text=True).lower()

    assert response.status_code == 200
    assert payload["execution_granted"] is False
    assert payload["approval_granted"] is False
    assert payload["human_authority_final"] is True
    assert payload["bank"]["software_controls_present"] is True
    assert payload["bank"]["single_pay_gateway"] is True
    assert payload["bank"]["direct_authorisation_bypass_allowed"] is False
    assert payload["bank"]["regulated_execution_enabled"] is False
    assert payload["bank"]["money_movement"] is False
    for forbidden in ("password", "private_key", "signing_key", "secret", "token"):
        assert forbidden not in serialized



def test_regulated_unlock_matrix_fails_closed_when_evidence_store_unavailable(monkeypatch):
    monkeypatch.setattr(
        smi_command_dashboard.sika_execution_gate,
        "capability_matrix",
        lambda: (_ for _ in ()).throw(
            smi_command_dashboard.bank_authorisation_store.BankEvidenceUnavailable(
                "store unavailable"
            )
        ),
    )
    unlock = smi_command_dashboard._regulated_unlock_matrix()
    assert unlock["evidence_available"] is False
    assert unlock["unlocked_count"] == 0
    assert unlock["all_unlocked"] is False
    assert all(value is False for value in unlock["capabilities"].values())


def test_smi_home_has_exactly_seven_unique_doors_and_truthful_mail_scope():
    command = smi_command_dashboard.status()
    doors = command["doors"]
    assert len(doors) == 7
    assert len({door["id"] for door in doors}) == 7
    assert [door["id"] for door in doors] == [
        "smi", "command", "interaction", "control", "lab", "studio", "recovery"
    ]
    assert command["interaction"]["phone"]["built"] is True
    assert command["interaction"]["walkie_talkie"]["built"] is True
    assert command["interaction"]["messages"]["built"] is True
    assert command["interaction"]["my_line"]["built"] is True
    assert command["interaction"]["oap_mail"]["built"] is True
    assert command["interaction"]["oap_mail"]["href"] == "/mail"
    assert command["interaction"]["oap_mail"]["mailbox_read_built"] is True
    assert command["interaction"]["oap_mail"]["inbox_receive_built"] is False
    assert command["interaction"]["oap_mail"]["inbound_transport_built"] is False
    assert command["interaction"]["incoming"]["href"] == "/linkup/incoming"
    assert command["interaction"]["recents"]["href"] == "/linkup/calls/recents"
    assert command["telecom"]["validation_passed"] is True
    assert command["telecom"]["software_control_plane_ready"] is True
    assert command["telecom"]["seven_stars"]["truth"] == "PROVEN"
    assert command["telecom"]["seven_stars"]["compliance"] in {"PROVEN", "BLOCKED"}


def test_smi_home_cockpit_is_low_noise_and_route_backed():
    command = smi_command_dashboard.status()
    assert [item["id"] for item in command["cockpit"]] == [
        "brain", "graphs", "monitors", "signals", "incoming", "nexus"
    ]
    assert command["interaction"]["phone"]["href"] == "/linkup?intent=link-call"
    assert command["interaction"]["walkie_talkie"]["href"] == "/ptt"
    assert command["interaction"]["messages"]["href"] == "/linkup?intent=message"
    assert command["interaction"]["my_line"]["href"] == "/my-line"


def test_smi_essential_controls_have_clear_labels_functions_owners_and_real_routes(client):
    command = smi_command_dashboard.status()
    controls = command["sovereign_ui"]["essential_controls"]

    assert [control["id"] for control in controls] == [
        "smi_chat",
        "intelligence",
        "movement",
        "learning",
        "memory",
        "protection",
        "war_room",
        "recovery",
        "founder_final",
    ]
    assert len({control["id"] for control in controls}) == len(controls)

    expected = {
        "smi_chat": ("Talk to SMI", "/mission/ollama", "SMI"),
        "intelligence": ("Intelligence", "/mission/agents", "SMI"),
        "movement": ("Movement", "/movement", "Movement Intelligence"),
        "learning": ("Learning", "/mission/improvement", "HRM + SMI"),
        "memory": ("Memory", "/mission/organism", "HRM / JOOG"),
        "protection": ("Protection", "/mission/war-room", "Guardian"),
        "war_room": ("War Room", "/mission/war-room", "War Room"),
        "recovery": ("Recovery", "/mission/war-room", "Recovery"),
        "founder_final": ("Founder Final", "/mission/war-room", "Human Authority"),
    }

    for control in controls:
        label, href, owner = expected[control["id"]]
        assert control["label"] == label
        assert control["href"] == href
        assert control["owner"] == owner
        assert control["function"].strip()
        assert control["route_label"].strip()
        response = client.get(href)
        assert response.status_code == 200, (control["id"], href, response.status_code)


def test_smi_home_renders_clear_control_functions_and_founder_final_route(client):
    page = client.get("/mission/smi").get_data(as_text=True)

    for label in (
        "Talk to SMI",
        "Intelligence",
        "Movement",
        "Learning",
        "Memory",
        "Protection",
        "War Room",
        "Recovery",
        "Founder Final",
    ):
        assert label in page

    assert 'href="/mission/war-room"' in page
    assert 'href="/mission/improvement"' in page
    assert 'href="/mission/organism"' in page
    assert "clear function · real route · named owner" in page


def test_smi_command_dashboard_exposes_truthful_inference_readiness():
    command = smi_command_dashboard.status()
    inference = command["inference"]
    assert set(inference) == {
        "first_party_ready", "local_reachable", "local_model_available",
        "local_reason", "bridge_configured", "worker_recently_seen",
        "durable_worker_fresh", "fallback_configured", "truth",
    }
    assert inference["truth"] in {"FIRST_PARTY_READY", "FIRST_PARTY_BLOCKED"}


def test_smi_command_dashboard_front_surface_has_backend_controls(client):
    page = client.get("/mission/smi").get_data(as_text=True)
    assert "SMI Inference" in page
    assert "Check backend" in page
    assert "Talk to SMI" in page
    assert "Start the OAP Core worker" in page



def test_smi_command_dashboard_puts_important_signals_first():
    command = smi_command_dashboard.status()
    signals = command["important_signals"]
    assert len(signals) == 7
    assert signals[0]["id"] == "inference"
    assert signals[0]["label"] == "SMI Inference"
    assert signals[-1]["id"] == "human_authority"


def test_civilian_protection_uses_existing_read_only_dashboard(client):
    response = client.get("/mission/smi/status")
    assert response.status_code == 200
    protection = response.get_json()["civilian_protection"]
    assert len(protection["divisions"]) == 7
    assert protection["production_verified"] is False
    assert protection["independent_execution"] is False
    assert all(
        item["operational_state"] == "unverified"
        for item in protection["divisions"]
    )
    page = client.get("/mission/smi").get_data(as_text=True)
    assert "Defence &amp; Protection" in page
    for item in protection["divisions"]:
        assert item["name"] in page


def test_civilian_protection_links_reuse_existing_routes(client):
    from flask import url_for

    page = client.get("/mission/smi").get_data(as_text=True)
    with client.application.test_request_context():
        tracker = url_for("humanitarian_tracker.dashboard")
        refresh = url_for("humanitarian_tracker.status", refresh=1)
    for route in (
        "/mission/war-room", "/mission/infrastructure",
        "/mission/studio/threat-posture", "/mission/intelligence",
        "/mission/judgement", "/mission/organism", tracker, refresh,
    ):
        assert f'href="{route}"' in page
    assert "Personal emergency preparation (not saved)" in page
    assert page.count('type="checkbox"') >= 4


def test_protection_inbox_and_founder_actions(client, csrf, monkeypatch):
    from mission_control import smi_receipt_backend

    monkeypatch.setattr(
        smi_receipt_backend, "civilian_protection_inbox",
        lambda owner: {"available": True, "incidents": (), "external_delivery": False},
    )
    page = client.get("/mission/smi?protection=1").get_data(as_text=True)
    assert "Record incident" in page
    assert "Verify durable HRM write/readback" in page
    calls = []

    def record(owner, **kwargs):
        calls.append((owner, kwargs))
        return {"ok": True, "receipt_id": "test-receipt", "restoration_verified": False}

    monkeypatch.setattr(smi_receipt_backend, "record_civilian_protection_event", record)
    url = "/mission/smi/protection/event"
    assert client.post(url, data={"action": "report"}).status_code == 403
    assert not calls
    response = client.post(
        url, data={**csrf, "action": "report", "category": "security", "severity": "urgent"},
    )
    assert response.status_code == 303
    assert calls[0][1]["category"] == "security"
    response = client.post(url, data={**csrf, "action": "recovery_probe"})
    assert response.get_json()["restoration_verified"] is False


def test_protection_requires_authenticated_founder(anonymous_client):
    assert anonymous_client.get("/mission/smi/protection/monitor").status_code == 401
    assert anonymous_client.post("/mission/smi/protection/event").status_code == 401


def test_protection_receipt_rejects_invalid_inputs_and_no_durable_store(monkeypatch):
    import pytest

    from mission_control import smi_receipt_backend as backend

    owner = "11111111-1111-4111-8111-111111111111"
    monkeypatch.setattr(backend, "_hrm_database_url", lambda: "")
    assert backend.civilian_protection_inbox(owner)["available"] is False
    with pytest.raises(ValueError):
        backend.record_civilian_protection_event(owner, action="dispatch")
    with pytest.raises(ValueError):
        backend.record_civilian_protection_event(owner, action="report", category="unknown")
    assert backend.record_civilian_protection_event(
        owner, action="report", category="security", severity="urgent",
    )["ok"] is False
    assert backend.record_civilian_protection_event(owner, action="recovery_probe")["ok"] is False


def test_protection_inventory_contains_seven_targets_per_division(client):
    protection = client.get("/mission/smi/status").get_json()["civilian_protection"]
    assert protection["target_count"] == 49
    assert all(len(item["targets"]) == 7 for item in protection["divisions"])
    assert all(
        target["operational_state"] == "unverified"
        for item in protection["divisions"] for target in item["targets"]
    )


def test_protection_isolated_restore_drill(monkeypatch):
    from mission_control import smi_receipt_backend as backend

    owner = "11111111-1111-4111-8111-111111111111"
    monkeypatch.setattr(
        backend, "civilian_protection_inbox",
        lambda owner_id: {"available": True, "incidents": ({"incident_id": "example"},)},
    )
    result = backend.civilian_protection_restore_drill(owner)
    assert result["ok"] is True
    assert result["records_checked"] == 1
    assert result["production_restoration_verified"] is False
    assert len(result["snapshot_sha256"]) == 64
    monkeypatch.setattr(
        backend, "civilian_protection_inbox",
        lambda owner_id: {"available": False, "incidents": ()},
    )
    assert backend.civilian_protection_restore_drill(owner)["ok"] is False


def test_protection_monitor_returns_private_alerts_and_unknown_state(client, monkeypatch):
    from mission_control import organism_runtime, postgres_db, smi_receipt_backend

    monkeypatch.setattr(
        postgres_db, "postgres_status",
        lambda: {"reachable": True, "initialized": True},
    )
    monkeypatch.setattr(
        organism_runtime, "civilian_protection_observation",
        lambda: {"fresh": False, "observed": False},
    )
    monkeypatch.setattr(
        smi_receipt_backend, "civilian_protection_inbox",
        lambda owner: {"available": True, "incidents": (
            {"severity": "urgent", "acknowledged": False, "resolved_reported": False},
            {"severity": "routine", "acknowledged": True, "resolved_reported": False},
            {"severity": "urgent", "acknowledged": False, "resolved_reported": True},
        )},
    )
    response = client.get("/mission/smi/protection/monitor")
    payload = response.get_json()
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert payload["recent_unacknowledged"] == 1
    assert payload["recent_urgent_unacknowledged"] == 1
    assert "Scheduled worker evidence missing or stale" in payload["service_alerts"]
    assert payload["external_delivery"] is False
    monkeypatch.setattr(
        smi_receipt_backend, "civilian_protection_inbox",
        lambda owner: {"available": False, "incidents": ()},
    )
    payload = client.get("/mission/smi/protection/monitor").get_json()
    assert payload["recent_unacknowledged"] is None
    assert payload["recent_urgent_unacknowledged"] is None
    assert "Private incident inbox unavailable" in payload["service_alerts"]


def test_real_postgres_protection_incident_lifecycle(monkeypatch):
    import os
    from uuid import uuid4

    import pytest

    from mission_control import mail_outbound
    from mission_control import smi_receipt_backend as backend

    if os.environ.get("OAP_REAL_POSTGRES_PROOF") != "1":
        pytest.skip("explicit isolated CI PostgreSQL proof only")
    # Fixed ephemeral CI target, never a configurable production database.
    monkeypatch.setenv(
        "OAP_HRM_DATABASE_URL",
        "postgresql://postgres:postgres@127.0.0.1:5432/oap_ci?sslmode=disable",
    )
    owner, other = str(uuid4()), str(uuid4())
    with backend._connect_postgres() as connection:
        backend._init_postgres_schema(connection)
    try:
        report = backend.record_civilian_protection_event(
            owner, action="report", category="security", severity="urgent",
        )
        assert report["ok"] is True
        assert len(report["read_back_checksum_sha256"]) == 64
        incident = report["incident_id"]
        inbox = backend.civilian_protection_inbox(owner)
        assert inbox["available"] is True
        row = inbox["incidents"][0]
        assert row["incident_id"] == incident
        assert row["acknowledged"] is False
        assert backend.civilian_protection_inbox(other)["incidents"] == ()
        with pytest.raises(ValueError, match="incident_not_found"):
            backend.record_civilian_protection_event(
                other, action="acknowledge", incident_id=incident,
            )
        # Test the real database's one-attempt reservation. The relay is a
        # controlled test boundary, not evidence of external delivery.
        sends = []
        monkeypatch.setattr(
            mail_outbound, "status",
            lambda: {"send_enabled": True, "relay_configured": True},
        )

        def relay(**kwargs):
            sends.append(kwargs)
            return {"accepted_by_relay": True, "message_id": "ci-only"}

        monkeypatch.setattr(mail_outbound, "send", relay)
        with pytest.raises(ValueError, match="active_incident_not_found"):
            backend.civilian_protection_mail_alert(
                other, incident_id=incident, verified_email="other@example.invalid",
            )
        alert = backend.civilian_protection_mail_alert(
            owner, incident_id=incident, verified_email="owner@example.invalid",
        )
        assert alert["ok"] is True
        assert alert["recipient_delivery_proven"] is False
        assert sends[0]["recipients"] == ["owner@example.invalid"]
        replay = backend.civilian_protection_mail_alert(
            owner, incident_id=incident, verified_email="owner@example.invalid",
        )
        assert replay["ok"] is False
        assert len(sends) == 1
        ack = backend.record_civilian_protection_event(
            owner, action="acknowledge", incident_id=incident,
        )
        assert ack["ok"] is True
        assert backend.civilian_protection_inbox(owner)["incidents"][0]["acknowledged"] is True
        resolution = backend.record_civilian_protection_event(
            owner, action="resolve_reported", incident_id=incident,
        )
        assert resolution["ok"] is True
        assert resolution["restoration_verified"] is False
        assert backend.civilian_protection_inbox(owner)["incidents"][0]["resolved_reported"] is True
        drill = backend.civilian_protection_restore_drill(owner)
        assert drill["isolated_restore_verified"] is True
        assert drill["production_restoration_verified"] is False
        evidence = backend.civilian_protection_restore_evidence(owner)
        assert evidence["ok"] is True
        assert evidence["durable_recovery_receipt"] is True
        assert len(evidence["read_back_checksum_sha256"]) == 64
        assert evidence["production_restoration_verified"] is False
        probe = backend.record_civilian_protection_event(owner, action="recovery_probe")
        assert probe["ok"] is True
        assert probe["external_delivery"] is False
    finally:
        with backend._connect_postgres() as connection, connection.cursor() as cursor:
            cursor.execute(
                "DELETE FROM smi_evidence_receipts WHERE receipt_kind=%s "
                "AND payload_json->>'owner_id' IN (%s,%s)",
                (backend._PROTECTION_KIND, owner, other),
            )
            connection.commit()


def test_protection_mail_uses_authenticated_verified_email_not_form_recipient(client, csrf, monkeypatch):
    from mission_control import smi_receipt_backend

    calls = []

    def alert(owner, **kwargs):
        calls.append(kwargs)
        return {"ok": True, "accepted_by_relay": True, "recipient_delivery_proven": False}

    monkeypatch.setattr(smi_receipt_backend, "civilian_protection_mail_alert", alert)
    response = client.post(
        "/mission/smi/protection/event",
        data={**csrf, "action": "mail_alert", "incident_id": "id", "email": "other@example.invalid"},
    )
    assert response.status_code == 202
    assert calls == [{"incident_id": "id", "verified_email": "member@example.test"}]
    assert response.get_json()["recipient_delivery_proven"] is False
