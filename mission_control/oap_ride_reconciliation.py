# ruff: noqa: I001
"""Ride adapter over canonical SIKA runtime reconciliation."""
from __future__ import annotations
import hashlib
import json
import re
import uuid
from decimal import Decimal
from typing import Any
from . import approval_service, authority, oap_ride_payment_bridge, postgres_db, sika_journal_store, sika_runtime_reconciliation, sika_secure_provider_runtime

def reconcile_ride_payment(
    *,
    booking_id: object,
    journal: object,
    provider_id: object,
    provider_reference: object,
    journal_reference: object,
    amount: object,
    currency: object,
    settlement_status: object,
    evidence_hash: object,
) -> dict[str, Any]:
    projection=oap_ride_payment_bridge.projection(booking_id=booking_id)
    if not projection.get("bound"):
        raise ValueError("ride_payment_not_bound")
    if str(projection.get("payment_status") or "") == "MISSING":
        raise ValueError("ride_payment_intent_missing")
    settlement=sika_runtime_reconciliation.receipt(
        provider_id=provider_id,
        provider_reference=provider_reference,
        journal_reference=journal_reference,
        amount=amount,
        currency=currency,
        settlement_status=settlement_status,
        evidence_hash=evidence_hash,
    )
    evidence=projection.get("submission_evidence") or {}
    if (
        evidence.get("outcome") != "ACCEPTED"
        or evidence.get("provider_id") != settlement.provider_id
        or evidence.get("provider_reference") != settlement.provider_reference
        or not evidence.get("evidence_hash")
        or settlement.amount * 100 != Decimal(str(projection.get("amount_minor") or 0))
        or settlement.currency != projection.get("currency")
    ):
        raise ValueError("ride_settlement_payment_mismatch")
    # An explicit canonical reference is required; never guess a journal from amount.
    expected_reference=f"payment:{projection['payment_id']}"
    if settlement.journal_reference != expected_reference:
        raise ValueError("ride_settlement_journal_reference_mismatch")
    journal_id=getattr(journal,"journal_id",None)
    if not journal_id:
        raise ValueError("ride_settlement_journal_required")
    persisted=sika_journal_store.read_batch(journal_id)
    if persisted is None or persisted.reference != expected_reference:
        raise ValueError("ride_settlement_journal_not_found")
    if {line.currency for line in persisted.lines} != {settlement.currency}:
        raise ValueError("ride_settlement_journal_currency_mismatch")
    result=sika_runtime_reconciliation.reconcile(journal=persisted,settlement=settlement)
    payload=result.as_dict()
    payload.update({
        "booking_id":str(booking_id),
        "payment_id":projection.get("payment_id"),
        "ride_payment_bound":True,
        "durable_journal_readback":True,
        "external_receipt_authenticity_verified":False,
        "independent_settlement_verified":False,
        "money_moved_by_ride_adapter":False,
    })
    return payload


def _unique_json_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_settlement_field")
        result[key] = value
    return result


def authenticate_settlement_callback(
    *, booking_id: object, journal: object, body: bytes,
    timestamp: object, signature: object,
) -> dict[str, Any]:
    """Read-only check of a new provider callback against canonical Ride evidence.

    HMAC proves possession of a configured shared secret, not independent
    bank settlement. No historical callback is retroactively authenticated.
    The normalized final-settlement contract must be supported by the provider.
    """
    if not isinstance(body, bytes) or not 0 < len(body) <= 16384:
        raise ValueError("invalid_settlement_callback_body")
    verification = sika_secure_provider_runtime.verify_webhook(
        kind="payment", body=body, timestamp=timestamp, signature=signature,
    )
    if verification.get("signature_verified") is not True or verification.get("timestamp_verified") is not True:
        raise PermissionError("settlement_callback_signature_invalid")
    payload = json.loads(body.decode("utf-8"), object_pairs_hook=_unique_json_fields)
    required = {
        "event_id", "event_type", "payment_id", "provider_reference",
        "amount", "currency", "status",
    }
    if not isinstance(payload, dict) or not required <= payload.keys():
        raise ValueError("settlement_callback_fields_required")
    if payload["event_type"] != "payment.settled" or payload["status"] != "SETTLED":
        raise ValueError("final_settlement_event_required")
    if not isinstance(payload["event_id"], str) or not re.fullmatch(r"[A-Za-z0-9._:-]{8,120}", payload["event_id"]):
        raise ValueError("invalid_settlement_event_id")
    if not isinstance(payload["amount"], str) or not re.fullmatch(r"[0-9]{1,20}[.][0-9]{2}", payload["amount"]):
        raise ValueError("invalid_settlement_amount")
    if not isinstance(payload["currency"], str) or not re.fullmatch(r"[A-Z]{3}", payload["currency"]):
        raise ValueError("invalid_settlement_currency")
    projection = oap_ride_payment_bridge.projection(booking_id=booking_id)
    if projection.get("bound") is not True or payload["payment_id"] != projection.get("payment_id"):
        raise ValueError("settlement_callback_payment_mismatch")
    if projection.get("payment_status") != "SETTLED":
        raise ValueError("settlement_intent_not_final")
    normalized = sika_secure_provider_runtime.webhook_receipt(
        kind="payment", payload=payload, idempotency_key=payload["event_id"],
    )
    digest = hashlib.sha256(body).hexdigest()
    result = reconcile_ride_payment(
        booking_id=booking_id, journal=journal,
        provider_id=normalized["provider_id"],
        provider_reference=payload["provider_reference"],
        journal_reference=f"payment:{payload['payment_id']}",
        amount=payload["amount"], currency=payload["currency"],
        settlement_status="SETTLED", evidence_hash=digest,
    )
    return {
        **result,
        "callback_signature_verified": True,
        "callback_body_sha256": digest,
        "provider_event_id": payload["event_id"],
        "provider_id": normalized["provider_id"],
        "journal_id": str(getattr(journal, "journal_id", "")),
        "independent_settlement_verified": False,
        "durable_callback_evidence_recorded": False,
        "replay_recorded": False,
        "money_moved": False,
    }


SETTLEMENT_AUDIT_ACTION = "TRANSPORT_SIGNED_SETTLEMENT_MATCH_RECORDED"


def record_authenticated_settlement(*, actor_id: object, result: dict[str, Any]) -> dict[str, Any]:
    """Record a freshly authenticated match; does not certify external cash."""
    if result.get("state") != "MATCHED" or result.get("callback_signature_verified") is not True:
        raise ValueError("authenticated_settlement_match_required")
    if result.get("durable_journal_readback") is not True:
        raise ValueError("settlement_journal_readback_required")
    actor = str(uuid.UUID(str(actor_id)))
    event_key = hashlib.sha256(json.dumps(
        [result["provider_id"], result["provider_event_id"]],
        separators=(",", ":"),
    ).encode()).hexdigest()
    body_digest = result.get("callback_body_sha256")
    if not isinstance(body_digest, str) or not re.fullmatch(r"[0-9a-f]{64}", body_digest):
        raise ValueError("invalid_settlement_body_digest")
    fingerprint = hashlib.sha256(json.dumps(
        [event_key, body_digest, result["booking_id"], result["payment_id"], result["journal_id"]],
        separators=(",", ":"),
    ).encode()).hexdigest()
    with postgres_db.connect() as connection:
        record = authority.require_human_authority(connection, actor)
        if int(record["authority_level"]) != 0:
            raise PermissionError("human_authority_level_required")
        # Serialize the lookup and append using the existing audit chain lock.
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (24680259,))
        previous = connection.execute(
            """SELECT metadata->>'fingerprint' FROM audit_events
               WHERE action=%s AND metadata->>'event_key'=%s
               ORDER BY event_seq DESC LIMIT 1""",
            (SETTLEMENT_AUDIT_ACTION, event_key),
        ).fetchone()
        if previous is not None:
            if previous[0] != fingerprint:
                raise ValueError("conflicting_settlement_event_replay")
            replay = True
        else:
            approval_service._write_audit(
                connection, actor_id=actor, action=SETTLEMENT_AUDIT_ACTION,
                target=event_key, reason="Founder recorded signed provider event and journal match.",
                correlation_id=str(uuid.uuid4()),
                metadata={
                    "event_key": event_key, "fingerprint": fingerprint,
                    "body_sha256": body_digest,
                    "payment_hash": hashlib.sha256(str(result["payment_id"]).encode()).hexdigest(),
                    "journal_hash": hashlib.sha256(str(result["journal_id"]).encode()).hexdigest(),
                    "callback_signature_verified": True, "journal_matched": True,
                    "independent_settlement_verified": False, "money_moved": False,
                    "human_authority_final": True,
                },
            )
            replay = False
        connection.commit()
    return {
        **result, "durable_callback_evidence_recorded": True,
        "replay_recorded": replay, "evidence_fingerprint": fingerprint,
        "independent_settlement_verified": False, "money_moved": False,
    }


def readback_ride_settlement(*, actor_id: object, booking_id: object, journal: object) -> dict[str, Any]:
    """Read provider settlement only for a canonical Ride payment and audited match."""
    actor = str(uuid.UUID(str(actor_id)))
    projection = oap_ride_payment_bridge.projection(booking_id=booking_id)
    evidence = projection.get("submission_evidence") or {}
    if (projection.get("bound") is not True or projection.get("payment_status") != "SETTLED"
            or evidence.get("outcome") != "ACCEPTED"
            or not evidence.get("provider_id") or not evidence.get("provider_reference")):
        raise ValueError("settlement_readback_binding_required")
    payment_id = str(projection["payment_id"])
    journal_id = str(getattr(journal, "journal_id", ""))
    payment_hash = hashlib.sha256(payment_id.encode()).hexdigest()
    journal_hash = hashlib.sha256(journal_id.encode()).hexdigest()
    with postgres_db.connect(readonly=True) as connection:
        record = authority.require_human_authority(connection, actor)
        if int(record["authority_level"]) != 0:
            raise PermissionError("human_authority_level_required")
        previous = connection.execute(
            """SELECT 1 FROM audit_events
               WHERE action=%s AND metadata->>'payment_hash'=%s
                 AND metadata->>'journal_hash'=%s
                 AND metadata->>'callback_signature_verified'='true'
                 AND metadata->>'journal_matched'='true' LIMIT 1""",
            (SETTLEMENT_AUDIT_ACTION, payment_hash, journal_hash),
        ).fetchone()
        if previous is None:
            raise ValueError("signed_settlement_audit_required")
    observed = sika_secure_provider_runtime.read_settlement(
        provider_id=evidence["provider_id"], payment_id=payment_id,
        provider_reference=evidence["provider_reference"],
    )
    result = reconcile_ride_payment(
        booking_id=booking_id, journal=journal,
        provider_id=observed["provider_id"], provider_reference=observed["provider_reference"],
        journal_reference=f"payment:{payment_id}", amount=observed["amount"],
        currency=observed["currency"], settlement_status=observed["status"],
        evidence_hash=observed["response_sha256"],
    )
    if result["state"] != "MATCHED":
        raise ValueError("settlement_readback_reconciliation_mismatch")
    digest = observed["response_sha256"]
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("invalid_settlement_readback_digest")
    if result.get("payment_id") != payment_id or result.get("durable_journal_readback") is not True:
        raise ValueError("settlement_readback_binding_changed")
    fingerprint = hashlib.sha256(json.dumps(
        [payment_hash, journal_hash, observed["provider_id"], digest],
        separators=(",", ":"),
    ).encode()).hexdigest()
    with postgres_db.connect() as connection:
        record = authority.require_human_authority(connection, actor)
        if int(record["authority_level"]) != 0:
            raise PermissionError("human_authority_level_required")
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (24680259,))
        current = connection.execute(
            """SELECT 1 FROM oap_ride_payment_bindings b
               JOIN oap_sika_payment_intents p ON p.payment_id=b.payment_id
               JOIN oap_sika_journals j ON j.reference='payment:'||p.payment_id
               WHERE b.booking_id=%s AND b.payment_id=%s AND j.journal_id=%s
                 AND p.status='SETTLED' AND p.provider_reference=%s
                 AND p.amount=%s AND p.currency=%s
                 AND j.reversal_of IS NULL
                 AND NOT EXISTS (SELECT 1 FROM oap_sika_journals rev
                                 WHERE rev.reversal_of=j.journal_id)
                 AND NOT EXISTS (SELECT 1 FROM oap_sika_journals other
                                 WHERE other.reference=j.reference
                                   AND other.journal_id<>j.journal_id)
                 AND NOT EXISTS (SELECT 1 FROM oap_sika_reconciliation_exceptions x
                                 WHERE x.payment_id=p.payment_id
                                   AND x.resolution_status IN ('OPEN','IN_REVIEW'))
               LIMIT 1""",
            (str(booking_id), payment_id, journal_id, observed["provider_reference"],
             observed["amount"], observed["currency"]),
        ).fetchone()
        if current is None:
            raise ValueError("settlement_readback_current_evidence_conflict")
        prior = connection.execute(
            """SELECT 1 FROM audit_events WHERE action=%s
               AND metadata->>'fingerprint'=%s LIMIT 1""",
            (READBACK_AUDIT_ACTION, fingerprint),
        ).fetchone()
        if prior is None:
            approval_service._write_audit(
                connection, actor_id=actor, action=READBACK_AUDIT_ACTION,
                target=fingerprint, reason="Provider read-only settlement response matched recorded payment.",
                correlation_id=str(uuid.uuid4()),
                metadata={
                    "fingerprint": fingerprint, "payment_hash": payment_hash,
                    "journal_hash": journal_hash, "response_sha256": digest,
                    "provider_readback_observed": True, "journal_matched": True,
                    "independent_settlement_verified": False,
                    "money_moved": False, "human_authority_final": True,
                },
            )
        connection.commit()
    return {
        **result, "provider_readback_observed": True,
        "response_sha256": digest, "evidence_fingerprint": fingerprint,
        "independent_settlement_verified": False,
        "durable_readback_recorded": True, "duplicate_readback": prior is not None,
        "money_moved": False,
    }


READBACK_AUDIT_ACTION = "TRANSPORT_PROVIDER_READBACK_MATCH_RECORDED"

