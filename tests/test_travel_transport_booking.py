from __future__ import annotations

import pytest
from flask import Flask

from mission_control import global_transport_views, travel_transport_booking


def _app():
    app = Flask(__name__)
    app.secret_key = "test-secret"
    app.register_blueprint(global_transport_views.bp)
    return app


def test_travel_transport_modes_are_explicit():
    current = travel_transport_booking.status()
    assert current["modes"] == ["bus", "ferry", "flight", "rail"]
    assert current["quote_ready"] is True
    assert current["hold_ready"] is True
    assert current["reservation_ready"] is True
    assert current["ticket_issuance_software_ready"] is True
    assert current["raw_licence_evidence_required_in_chat"] is False
    assert current["raw_licence_evidence_exposed"] is False


def test_quote_reuses_direct_transport_inventory(monkeypatch):
    monkeypatch.setattr(
        travel_transport_booking.travel_marketplace,
        "quote_direct",
        lambda payload: {
            "category": "transport",
            "listing_id": "listing-1",
            "total_price_minor": 5500,
            "currency": "GBP",
        },
    )
    result = travel_transport_booking.quote(
        {
            "mode": "rail",
            "listing_id": "listing-1",
            "starts_at": "2026-10-04T10:00:00+00:00",
            "ends_at": "2026-10-04T11:00:00+00:00",
        }
    )
    assert result["mode"] == "rail"
    assert result["journey_segment_type"] == "rail"
    assert result["reservation_confirmed"] is False
    assert result["ticket_issued"] is False


def test_quote_rejects_non_transport_inventory(monkeypatch):
    monkeypatch.setattr(
        travel_transport_booking.travel_marketplace,
        "quote_direct",
        lambda payload: {"category": "stay"},
    )
    with pytest.raises(ValueError, match="transport_listing_required"):
        travel_transport_booking.quote({"mode": "bus"})


def test_invalid_travel_mode_fails_closed():
    with pytest.raises(ValueError, match="invalid_travel_mode"):
        travel_transport_booking.quote({"mode": "teleport"})


def test_ticket_issuance_stays_locked_without_verified_gate(monkeypatch):
    monkeypatch.setattr(
        travel_transport_booking.transport_execution_evidence,
        "status",
        lambda: {
            "areas": {
                "ticket_issuance": {
                    "live_execution_authorised": False,
                    "verified": ["issuer_authority"],
                    "missing": [
                        "inventory_or_entitlement_proof",
                        "issued_ticket_receipt",
                    ],
                }
            }
        },
    )
    with pytest.raises(PermissionError, match="ticket_issuance_evidence_incomplete"):
        travel_transport_booking.issue_ticket(
            owner_identity_id="11111111-1111-4111-8111-111111111111",
            reservation_id="22222222-2222-4222-8222-222222222222",
            mode="flight",
            issued_ticket_receipt_hash="a" * 64,
        )


def test_travel_routes_are_registered():
    rules = {rule.rule for rule in _app().url_map.iter_rules()}
    assert "/transport/travel/status" in rules
    assert "/transport/travel/quote" in rules
    assert "/transport/travel/hold" in rules
    assert "/transport/travel/reservations" in rules
    assert "/transport/travel/reservations/confirm" in rules
    assert "/transport/travel/reservations/<reservation_id>/ticket" in rules


def test_travel_status_is_no_store(monkeypatch):
    monkeypatch.setattr(
        travel_transport_booking,
        "status",
        lambda: {
            "component": "OAP Journey Travel Booking",
            "modes": ["bus", "ferry", "flight", "rail"],
        },
    )
    response = _app().test_client().get("/transport/travel/status")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store, private"


@pytest.mark.parametrize("reachable,complete,authorised,expected", [
    (True, True, True, True),
    (False, True, True, False),
    (True, False, True, False),
    (True, True, False, False),
])
def test_ticket_gate_requires_reachable_complete_consistent_evidence(
    monkeypatch, reachable, complete, authorised, expected
):
    requirements = list(
        travel_transport_booking.transport_execution_evidence.EXECUTION_REQUIREMENTS[
            "ticket_issuance"
        ]
    )
    recorded = requirements if complete else requirements[:1]
    monkeypatch.setattr(
        travel_transport_booking.transport_execution_evidence, "status",
        lambda: {"store_reachable": reachable, "areas": {"ticket_issuance": {
            "live_execution_authorised": authorised,
            "verified": recorded,
            "missing": [],
        }}},
    )
    gate = travel_transport_booking._ticket_gate()
    assert gate["authorised"] is expected
    assert gate["evidence_store_reachable"] is reachable
    assert gate["verified"] == (recorded if reachable else [])
    assert gate["missing"] == [
        requirement for requirement in requirements if requirement not in gate["verified"]
    ]


def test_fare_comparison_groups_observed_prices_and_rejects_unknown(monkeypatch):
    def fake_quote(payload):
        key = payload["listing_id"]
        if key == "missing":
            raise ValueError("direct_supply_not_available")
        return {
            "category": "transport", "listing_id": key, "slot_id": key,
            "title": key, "total_price_minor": {"bus": 200, "rail": 500}.get(key, 100),
            "requested_quantity": 1, "currency": "EUR" if key == "ferry" else "GBP",
            "price_basis": "per_person", "observed_at": "2026-11-29T10:00:00+00:00",
            "observed_not_inferred": key != "unverified",
        }

    monkeypatch.setattr(travel_transport_booking.travel_marketplace, "quote_direct", fake_quote)
    options = [
        {"mode": "rail", "listing_id": "rail"},
        {"mode": "bus", "listing_id": "bus"},
        {"mode": "ferry", "listing_id": "ferry"},
        {"mode": "bus", "listing_id": "missing"},
        {"mode": "bus", "listing_id": "unverified"},
        {"mode": "rail", "listing_id": "bus"},
    ]
    report = travel_transport_booking.compare_fares({"options": options})
    assert report["observed_quotes"] == 3
    assert report["all_options_observed"] is False
    assert report["journey_equivalence_verified"] is False
    assert report["provider_mode_verified"] is False
    assert report["live_network_fares_verified"] is False
    assert report["booking_created"] is False
    assert report["payment_authorised"] is False
    gbp, eur = report["comparisons"]
    assert gbp["currency"] == "GBP"
    assert [item["total_price_minor"] for item in gbp["quotes"]] == [200, 500]
    assert gbp["lowest_observed_price_minor"] == 200
    assert eur["lowest_observed_price_minor"] is None
    assert [item["status"] for item in report["unavailable_options"]] == [
        "unavailable_or_invalid", "unverified_quote", "duplicate_inventory_slot",
    ]


@pytest.mark.parametrize("options", [[], [{}], [{}] * 8, [{}, None], "bus"])
def test_fare_comparison_rejects_invalid_option_sets(options):
    with pytest.raises(ValueError):
        travel_transport_booking.compare_fares({"options": options})


def test_fare_comparison_route_is_read_only_and_no_store(monkeypatch):
    calls = []

    def compare(payload):
        calls.append(payload)
        return {"booking_created": False, "payment_authorised": False}

    monkeypatch.setattr(travel_transport_booking, "compare_fares", compare)
    client = _app().test_client()
    payload = {"options": [{"mode": "bus"}, {"mode": "rail"}]}
    response = client.post("/transport/travel/compare-fares", json=payload)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store, private"
    assert response.get_json()["booking_created"] is False
    assert calls == [payload]
    assert client.post("/transport/travel/compare-fares", data="x" * 8193).status_code == 400
    assert len(calls) == 1


def test_existing_travel_page_exposes_official_affordability_references():
    from pathlib import Path

    from flask import render_template_string

    template = Path("mission_control/templates/travel.html").read_text(encoding="utf-8")
    app = _app()
    with app.test_request_context("/travel"):
        html = render_template_string(
            template, catalogue={"direct_count": 0, "direct": {"offers": []}},
        )
    assert 'id="affordable-travel"' in html
    assert "https://tfl.gov.uk/how-to-pay/check-travel-costs/bus-and-tram-fares" in html
    assert "https://tfl.gov.uk/how-to-pay/discounts-and-photocards/bus-and-tram-discount" in html
    assert "https://www.gov.uk/guidance/find-and-use-bus-open-data" in html
    assert "External reference links only" in html
    assert "No fare or saving is guaranteed" in html
    assert 'href="/travel?category=transport#direct-title"' in html


def test_direct_supply_quote_and_hold_filter_expired_inventory():
    from inspect import getsource

    from mission_control.travel_supply_core import PostgresTravelSupplyStore

    for method in (PostgresTravelSupplyStore.quote, PostgresTravelSupplyStore.create_hold):
        assert "AND s.ends_at>CURRENT_TIMESTAMP" in getsource(method)
