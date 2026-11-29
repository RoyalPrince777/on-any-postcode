# ruff: noqa: I001
from flask import Flask
import pytest

from mission_control import (
    global_transport_views,
    oap_ride_driver_accessibility,
    oap_ride_reconciliation,
)


def _app():
    app=Flask(__name__)
    app.secret_key="ride-accessibility-test"
    app.register_blueprint(global_transport_views.bp)
    return app


def test_driver_accessibility_route_registered():
    rules={rule.rule for rule in _app().url_map.iter_rules()}
    assert "/transport/ride/driver/accessibility" in rules


def test_driver_accessibility_migration_dry_run_is_bounded():
    state=oap_ride_driver_accessibility.init_schema(assume_yes=True,dry_run=True)
    assert state["migration"]=="0005_oap_ride_driver_accessibility"
    assert state["tables"]==1
    assert len(state["checksum"])==64


def test_driver_accessibility_rejects_bad_identity_before_store_access():
    with pytest.raises(ValueError,match="invalid_driver_identity_id"):
        oap_ride_driver_accessibility.set_capabilities(
            driver_identity_id="bad",capabilities={}
        )


def test_ride_reconciliation_requires_bound_payment(monkeypatch):
    monkeypatch.setattr(
        "mission_control.oap_ride_reconciliation.oap_ride_payment_bridge.projection",
        lambda booking_id: {"bound":False},
    )
    with pytest.raises(ValueError,match="ride_payment_not_bound"):
        oap_ride_reconciliation.reconcile_ride_payment(
            booking_id="00000000-0000-0000-0000-000000000001",
            journal=object(),provider_id="p",provider_reference="r",
            journal_reference="j",amount="1.00",currency="GBP",
            settlement_status="SETTLED",evidence_hash="x"
        )


def test_ride_reconciliation_reads_durable_payment_specific_journal(monkeypatch):
    from mission_control import sika_double_entry

    adapter = oap_ride_reconciliation
    projection = {
        "bound": True, "payment_id": "pay-1", "payment_status": "SETTLED",
        "amount_minor": 100, "currency": "GBP",
        "submission_evidence": {
            "provider_id": "p", "provider_reference": "r",
            "outcome": "ACCEPTED", "evidence_hash": "submission-hash",
        },
    }
    monkeypatch.setattr(adapter.oap_ride_payment_bridge, "projection", lambda **kwargs: projection)
    journal = sika_double_entry.validate_batch(
        journal_id="journal-1", reference="payment:pay-1",
        lines=[
            sika_double_entry.line(account_id="a", side="debit", amount="1.00", currency="GBP"),
            sika_double_entry.line(account_id="b", side="credit", amount="1.00", currency="GBP"),
        ],
    )
    monkeypatch.setattr(adapter.sika_journal_store, "read_batch", lambda journal_id: journal)
    arguments = {
        "booking_id": "00000000-0000-0000-0000-000000000001",
        "journal": journal, "provider_id": "p", "provider_reference": "r",
        "journal_reference": "payment:pay-1", "amount": "1.00",
        "currency": "GBP", "settlement_status": "SETTLED", "evidence_hash": "receipt-hash",
    }
    result = adapter.reconcile_ride_payment(**arguments)
    assert result["state"] == "MATCHED"
    assert result["durable_journal_readback"] is True
    assert result["independent_settlement_verified"] is False
    with pytest.raises(ValueError, match="ride_settlement_payment_mismatch"):
        adapter.reconcile_ride_payment(**(arguments | {"amount": "2.00"}))
    with pytest.raises(ValueError, match="ride_settlement_journal_reference_mismatch"):
        adapter.reconcile_ride_payment(**(arguments | {"journal_reference": "payment:other"}))
    monkeypatch.setattr(adapter.sika_journal_store, "read_batch", lambda journal_id: None)
    with pytest.raises(ValueError, match="ride_settlement_journal_not_found"):
        adapter.reconcile_ride_payment(**arguments)


def test_authenticated_settlement_callback_requires_exact_signed_final_event(monkeypatch):
    import hashlib
    import hmac
    import json
    import time
    from types import SimpleNamespace

    adapter = oap_ride_reconciliation
    monkeypatch.setenv("OAP_PAYMENT_PROVIDER_ID", "provider-1")
    monkeypatch.setenv("OAP_PAYMENT_PROVIDER_WEBHOOK_SECRET", "test-secret")
    monkeypatch.setenv("OAP_PAYMENT_PROVIDER_EXECUTION_ENABLED", "false")
    monkeypatch.setattr(
        adapter.oap_ride_payment_bridge, "projection",
        lambda **kwargs: {"bound": True, "payment_id": "pay-1", "payment_status": "SETTLED"},
    )
    monkeypatch.setattr(adapter, "reconcile_ride_payment", lambda **kwargs: {
        "state": "MATCHED", "independent_settlement_verified": False,
    })
    payload = {
        "event_id": "event-0001", "event_type": "payment.settled",
        "payment_id": "pay-1", "provider_reference": "ref-1",
        "amount": "12.00", "currency": "GBP", "status": "SETTLED",
    }
    timestamp = int(time.time())
    body = json.dumps(payload).encode()
    signature = hmac.new(
        b"test-secret", f"{timestamp}.".encode() + body, hashlib.sha256,
    ).hexdigest()
    arguments = {
        "booking_id": "booking-1", "journal": SimpleNamespace(journal_id="j1"),
        "body": body, "timestamp": timestamp, "signature": signature,
    }
    result = adapter.authenticate_settlement_callback(**arguments)
    assert result["callback_signature_verified"] is True
    assert result["callback_body_sha256"] == hashlib.sha256(body).hexdigest()
    assert result["independent_settlement_verified"] is False
    assert result["durable_callback_evidence_recorded"] is False
    with pytest.raises(PermissionError, match="settlement_callback_signature_invalid"):
        adapter.authenticate_settlement_callback(**(arguments | {"body": body + b" "}))
    captured = json.dumps(payload | {"status": "CAPTURED"}).encode()
    captured_signature = hmac.new(
        b"test-secret", f"{timestamp}.".encode() + captured, hashlib.sha256,
    ).hexdigest()
    with pytest.raises(ValueError, match="final_settlement_event_required"):
        adapter.authenticate_settlement_callback(**(arguments | {
            "body": captured, "signature": captured_signature,
        }))


def test_signed_settlement_audit_deduplicates_and_rejects_conflicting_event(monkeypatch):
    from contextlib import contextmanager

    adapter = oap_ride_reconciliation
    saved = []

    class Connection:
        def execute(self, sql, params):
            return self

        def fetchone(self):
            return (saved[0]["fingerprint"],) if saved else None

        def commit(self):
            pass

    @contextmanager
    def connect():
        yield Connection()

    monkeypatch.setattr(adapter.postgres_db, "connect", connect)
    monkeypatch.setattr(adapter.authority, "require_human_authority", lambda *args: {"authority_level": 0})
    monkeypatch.setattr(
        adapter.approval_service, "_write_audit",
        lambda connection, **kwargs: saved.append(kwargs["metadata"]),
    )
    actor = "00000000-0000-0000-0000-000000000001"
    result = {
        "state": "MATCHED", "callback_signature_verified": True,
        "durable_journal_readback": True, "provider_id": "p",
        "provider_event_id": "event-0001", "callback_body_sha256": "a" * 64,
        "booking_id": "b1", "payment_id": "pay-1", "journal_id": "j1",
    }
    first = adapter.record_authenticated_settlement(actor_id=actor, result=result)
    assert first["durable_callback_evidence_recorded"] is True
    assert first["replay_recorded"] is False
    assert first["independent_settlement_verified"] is False
    assert adapter.record_authenticated_settlement(actor_id=actor, result=result)["replay_recorded"] is True
    assert len(saved) == 1
    with pytest.raises(ValueError, match="conflicting_settlement_event_replay"):
        adapter.record_authenticated_settlement(actor_id=actor, result=result | {"callback_body_sha256": "b" * 64})
    with pytest.raises(ValueError, match="authenticated_settlement_match_required"):
        adapter.record_authenticated_settlement(actor_id=actor, result=result | {"callback_signature_verified": False})
    assert len(saved) == 1


def test_provider_readback_audit_requires_current_unreversed_payment(monkeypatch):
    from contextlib import contextmanager
    from types import SimpleNamespace

    adapter = oap_ride_reconciliation
    saved = []
    state = {"current": True, "signed": True}
    actor = "00000000-0000-0000-0000-000000000001"
    projection = {
        "bound": True, "payment_id": "pay-1", "payment_status": "SETTLED",
        "submission_evidence": {
            "outcome": "ACCEPTED", "provider_id": "p", "provider_reference": "ref-1",
        },
    }
    observed = {
        "provider_id": "p", "provider_reference": "ref-1",
        "amount": "12.00", "currency": "GBP", "status": "SETTLED",
        "response_sha256": "a" * 64,
    }

    class Connection:
        def execute(self, sql, params):
            self.row = None
            if "metadata->>'payment_hash'" in sql:
                self.row = (1,) if state["signed"] else None
            elif "JOIN oap_sika_journals" in sql:
                self.row = (1,) if state["current"] else None
            elif "metadata->>'fingerprint'" in sql:
                self.row = (1,) if saved else None
            return self

        def fetchone(self):
            return self.row

        def commit(self):
            pass

    @contextmanager
    def connect(*, readonly=False):
        yield Connection()

    monkeypatch.setattr(adapter.postgres_db, "connect", connect)
    monkeypatch.setattr(adapter.authority, "require_human_authority", lambda *args: {"authority_level": 0})
    monkeypatch.setattr(adapter.oap_ride_payment_bridge, "projection", lambda **kwargs: projection)
    monkeypatch.setattr(adapter.sika_secure_provider_runtime, "read_settlement", lambda **kwargs: observed)
    monkeypatch.setattr(adapter, "reconcile_ride_payment", lambda **kwargs: {
        "state": "MATCHED", "payment_id": "pay-1", "durable_journal_readback": True,
    })
    monkeypatch.setattr(
        adapter.approval_service, "_write_audit",
        lambda connection, **kwargs: saved.append(kwargs["metadata"]),
    )
    args = {"actor_id": actor, "booking_id": "b1", "journal": SimpleNamespace(journal_id="j1")}
    first = adapter.readback_ride_settlement(**args)
    assert first["durable_readback_recorded"] is True
    assert first["duplicate_readback"] is False
    assert first["independent_settlement_verified"] is False
    assert adapter.readback_ride_settlement(**args)["duplicate_readback"] is True
    assert len(saved) == 1
    state["current"] = False
    with pytest.raises(ValueError, match="current_evidence_conflict"):
        adapter.readback_ride_settlement(**args)
    state["signed"] = False
    with pytest.raises(ValueError, match="signed_settlement_audit_required"):
        adapter.readback_ride_settlement(**args)
    assert len(saved) == 1
