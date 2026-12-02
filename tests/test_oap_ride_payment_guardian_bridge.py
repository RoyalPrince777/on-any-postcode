# ruff: noqa: I001
from flask import Flask
import pytest

from mission_control import (
    global_transport_views,
    oap_ride_guardian,
    oap_ride_payment_bridge,
)


def _app():
    app=Flask(__name__)
    app.secret_key="ride-payment-guardian-test"
    app.register_blueprint(global_transport_views.bp)
    return app


def test_payment_bridge_and_guardian_analysis_routes_registered():
    rules={rule.rule for rule in _app().url_map.iter_rules()}
    assert "/transport/ride/bookings/<booking_id>/sika-payment" in rules
    assert "/transport/ride/bookings/<booking_id>/guardian/analyse" in rules


def test_payment_bridge_migration_dry_run_is_bounded():
    state=oap_ride_payment_bridge.init_schema(assume_yes=True,dry_run=True)
    assert state["migration"]=="0004_oap_ride_payment_bridge"
    assert state["tables"]==1
    assert len(state["checksum"])==64


def test_payment_bridge_rejects_bad_booking_before_store_access():
    with pytest.raises(ValueError,match="invalid_booking_id"):
        oap_ride_payment_bridge.bind(
            booking_id="bad",
            rider_identity_id="00000000-0000-0000-0000-000000000001",
            payment_id="pay-1",
        )


def test_guardian_distance_is_reasonable():
    distance=oap_ride_guardian._distance_m(51.4036,-0.1687,51.4036,-0.1687)
    assert distance == 0


def test_guardian_rejects_invalid_threshold_before_store_access():
    with pytest.raises(ValueError,match="invalid_guardian_threshold"):
        oap_ride_guardian.analyse_tracking(
            booking_id="00000000-0000-0000-0000-000000000001",
            identity_id="00000000-0000-0000-0000-000000000002",
            stop_minutes=0,
        )


def test_payment_bridge_rejects_another_riders_payment(monkeypatch):
    from types import SimpleNamespace

    bridge = oap_ride_payment_bridge
    monkeypatch.setattr(
        bridge.sika_payment_orchestrator, "read_intent",
        lambda payment: SimpleNamespace(payer_account_id="account-1"),
    )
    monkeypatch.setattr(
        bridge.sika_account_engine, "read_account",
        lambda account: SimpleNamespace(owner_reference="other-owner"),
    )

    def unexpected_store(*args, **kwargs):
        raise AssertionError("Foreign payment reached binding store")

    monkeypatch.setattr(bridge.postgres_db, "connect", unexpected_store)
    with pytest.raises(PermissionError, match="sika_payment_owner_mismatch"):
        bridge.bind(
            booking_id="00000000-0000-0000-0000-000000000001",
            rider_identity_id="00000000-0000-0000-0000-000000000002",
            payment_id="foreign-payment",
        )


def test_recorded_settlement_state_is_not_independent_proof(monkeypatch):
    from contextlib import contextmanager
    from decimal import Decimal
    from types import SimpleNamespace

    bridge = oap_ride_payment_bridge
    rider = "00000000-0000-0000-0000-000000000002"

    class Connection:
        def execute(self, sql, params):
            self.row = ("pay-1", rider) if "oap_ride_payment_bindings" in sql else None
            return self

        def fetchone(self):
            return self.row

    @contextmanager
    def connect(*, readonly=False):
        assert readonly is True
        yield Connection()

    monkeypatch.setattr(bridge.postgres_db, "connect", connect)
    monkeypatch.setattr(
        bridge.sika_payment_orchestrator, "read_intent",
        lambda payment: SimpleNamespace(
            payer_account_id="account-1", status="SETTLED",
            amount=Decimal("12.00"), currency="GBP",
        ),
    )
    monkeypatch.setattr(
        bridge.sika_account_engine, "read_account",
        lambda account: SimpleNamespace(owner_reference=rider),
    )
    result = bridge.projection(booking_id="00000000-0000-0000-0000-000000000001")
    assert result["settlement_recorded"] is True
    assert result["settlement_proven"] is False
    assert result["external_settlement_verified"] is False
