# ruff: noqa: I001
"""Ride adapter over canonical SIKA runtime reconciliation."""
from __future__ import annotations
from decimal import Decimal
from typing import Any
from . import oap_ride_payment_bridge, sika_journal_store, sika_runtime_reconciliation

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
