"""Mode-aware OAP Journey Travel booking over the existing first-party Supply Core.

Reuses OAP Direct inventory/holds/reservations. Adds transport-mode validation
and evidence-gated ticket issuance without storing raw provider or licence
material. No duplicate inventory or reservation tables are created.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any

from . import (
    approval_service,
    postgres_db,
    transport_execution_evidence,
    travel_marketplace,
)

TRAVEL_MODES = frozenset({"bus", "rail", "flight", "ferry"})
_RECEIPT_HASH = re.compile(r"^[0-9a-f]{64}$")


def _mode(value: object) -> str:
    mode = str(value or "").strip().lower()
    if mode not in TRAVEL_MODES:
        raise ValueError("invalid_travel_mode")
    return mode


def _ticket_gate() -> dict[str, Any]:
    status = transport_execution_evidence.status()
    areas = status.get("areas") if isinstance(status.get("areas"), dict) else {}
    ticket = areas.get("ticket_issuance")
    if not isinstance(ticket, dict):
        ticket = {}
    requirements = transport_execution_evidence.EXECUTION_REQUIREMENTS["ticket_issuance"]
    reachable = status.get("store_reachable") is True
    recorded = ticket.get("verified")
    verified = [
        requirement for requirement in requirements
        if reachable and isinstance(recorded, list) and requirement in recorded
    ]
    missing = [requirement for requirement in requirements if requirement not in verified]
    return {
        "authorised": reachable and not missing and ticket.get("live_execution_authorised") is True,
        "verified": verified,
        "missing": missing,
        "evidence_store_reachable": reachable,
    }


def quote(payload: dict[str, Any]) -> dict[str, Any]:
    """Quote existing OAP Direct transport inventory for one travel mode."""

    mode = _mode(payload.get("mode"))
    result = travel_marketplace.quote_direct(payload)
    if str(result.get("category")) != "transport":
        raise ValueError("transport_listing_required")
    return {
        **result,
        "mode": mode,
        "journey_segment_type": mode,
        "reservation_confirmed": False,
        "ticket_issued": False,
    }


def compare_fares(payload: dict[str, Any]) -> dict[str, Any]:
    """Compare up to seven explicit OAP Direct quotes; never infer a fare."""
    options = payload.get("options")
    if not isinstance(options, list) or not 2 <= len(options) <= 7:
        raise ValueError("two_to_seven_fare_options_required")
    if any(not isinstance(option, dict) for option in options):
        raise ValueError("invalid_fare_option")

    quotes = []
    unavailable = []
    seen = set()
    for number, option in enumerate(options, 1):
        try:
            result = quote(option)
        except ValueError:
            unavailable.append({"number": number, "status": "unavailable_or_invalid"})
            continue
        amount = result.get("total_price_minor")
        quantity = result.get("requested_quantity")
        currency = result.get("currency")
        basis = result.get("price_basis")
        slot = result.get("slot_id")
        if (result.get("observed_not_inferred") is not True
                or type(amount) is not int or amount < 0
                or type(quantity) is not int or quantity <= 0
                or not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency)
                or not isinstance(basis, str) or not basis
                or not isinstance(slot, str) or not slot
                or not result.get("observed_at")):
            unavailable.append({"number": number, "status": "unverified_quote"})
            continue
        if slot in seen:
            unavailable.append({"number": number, "status": "duplicate_inventory_slot"})
            continue
        seen.add(slot)
        quotes.append({
            "number": number, "requested_mode": result["mode"],
            "listing_id": result.get("listing_id"), "slot_id": slot,
            "title": result.get("title"), "starts_at": result.get("starts_at"),
            "ends_at": result.get("ends_at"), "observed_at": result["observed_at"],
            "total_price_minor": amount, "requested_quantity": quantity,
            "currency": currency, "price_basis": basis,
        })

    groups = {}
    for item in quotes:
        key = (item["currency"], item["requested_quantity"], item["price_basis"])
        groups.setdefault(key, []).append(item)
    comparisons = []
    for (currency, quantity, basis), items in groups.items():
        items.sort(key=lambda item: (item["total_price_minor"], item["number"]))
        comparisons.append({
            "currency": currency, "requested_quantity": quantity, "price_basis": basis,
            "quotes": items,
            "lowest_observed_price_minor": items[0]["total_price_minor"] if len(items) > 1 else None,
        })
    return {
        "source": "oap_direct", "requested_options": len(options),
        "observed_quotes": len(quotes), "unavailable_options": unavailable,
        "comparisons": comparisons,
        "all_options_observed": len(quotes) == len(options),
        "journey_equivalence_verified": False, "provider_mode_verified": False,
        "live_network_fares_verified": False, "ticket_issued": False,
        "booking_created": False, "payment_authorised": False,
        "truth_boundary": "Compare supplied inventory prices only; routes, fare rules, transfers and mode equivalence are not independently verified.",
    }


def hold(payload: dict[str, Any], *, buyer_identity_id: str) -> dict[str, Any]:
    """Create a capacity-backed hold for one transport segment."""

    mode = _mode(payload.get("mode"))
    result = travel_marketplace.create_buyer_hold(
        payload,
        buyer_identity_id=buyer_identity_id,
    )
    return {
        **result,
        "mode": mode,
        "journey_segment_type": mode,
        "reservation_confirmed": False,
        "ticket_issued": False,
    }


def reserve(payload: dict[str, Any], *, buyer_identity_id: str) -> dict[str, Any]:
    """Convert a hold into a human-confirmed pending travel reservation."""

    mode = _mode(payload.get("mode"))
    result = travel_marketplace.create_buyer_reservation(
        payload,
        buyer_identity_id=buyer_identity_id,
    )
    return {
        **result,
        "mode": mode,
        "journey_segment_type": mode,
        "ticket_issued": False,
    }


def confirm(
    payload: dict[str, Any],
    *,
    owner_identity_id: str,
) -> dict[str, Any]:
    """Confirm a supplier-owned travel reservation; ticket issuance remains separate."""

    mode = _mode(payload.get("mode"))
    result = travel_marketplace.confirm_supplier_reservation(
        payload,
        owner_identity_id=owner_identity_id,
    )
    return {
        **result,
        "mode": mode,
        "journey_segment_type": mode,
        "ticket_issued": str(result.get("pass_state")) == "ISSUED",
    }


def issue_ticket(
    *,
    owner_identity_id: str,
    reservation_id: object,
    mode: object,
    issued_ticket_receipt_hash: object,
) -> dict[str, Any]:
    """Mark an OAP travel ticket issued only after the governed ticket gate is proven."""

    travel_mode = _mode(mode)
    digest = str(issued_ticket_receipt_hash or "").strip().lower()
    if not _RECEIPT_HASH.fullmatch(digest):
        raise ValueError("issued_ticket_receipt_hash_required")

    gate = _ticket_gate()
    if not gate["authorised"]:
        raise PermissionError("ticket_issuance_evidence_incomplete")

    with postgres_db.connect() as connection:
        row = connection.execute(
            """SELECT r.reservation_id,r.state,r.pass_state,l.category
               FROM oap_supply_reservations r
               JOIN oap_supply_listings l ON l.listing_id=r.listing_id
               JOIN oap_supply_suppliers s ON s.supplier_id=r.supplier_id
               WHERE r.reservation_id=%s AND s.owner_identity_id=%s
               FOR UPDATE""",
            (reservation_id, owner_identity_id),
        ).fetchone()
        if row is None:
            raise PermissionError("reservation_not_owned_by_supplier")
        if str(row[1]) != "CONFIRMED":
            raise ValueError("reservation_not_confirmed")
        if str(row[3]) != "transport":
            raise ValueError("transport_reservation_required")
        if str(row[2]) == "ISSUED":
            return {
                "reservation_id": str(row[0]),
                "mode": travel_mode,
                "pass_state": "ISSUED",
                "ticket_issued": True,
                "idempotent_replay": True,
                "raw_ticket_receipt_stored": False,
            }

        updated = connection.execute(
            """UPDATE oap_supply_reservations
               SET pass_state='ISSUED',updated_at=CURRENT_TIMESTAMP
               WHERE reservation_id=%s
               RETURNING updated_at""",
            (reservation_id,),
        ).fetchone()
        approval_service._write_audit(
            connection,
            actor_id=owner_identity_id,
            action="OAP_TRAVEL_TICKET_ISSUED",
            target=str(reservation_id),
            reason="Evidence-gated OAP travel ticket issuance recorded.",
            correlation_id=hashlib.sha256(
                f"{reservation_id}|{digest}|{travel_mode}".encode()
            ).hexdigest()[:32],
            metadata={
                "passed": True,
                "mode": travel_mode,
                "issued_ticket_receipt_hash": digest,
                "raw_ticket_receipt_stored": False,
                "licence_evidence_exposed": False,
                "human_authority_final": True,
            },
        )
        connection.commit()

    return {
        "reservation_id": str(reservation_id),
        "mode": travel_mode,
        "pass_state": "ISSUED",
        "ticket_issued": True,
        "updated_at": updated[0].isoformat(),
        "raw_ticket_receipt_stored": False,
        "licence_evidence_exposed": False,
        "human_authority_final": True,
    }


def status() -> dict[str, Any]:
    gate = _ticket_gate()
    return {
        "component": "OAP Journey Travel Booking",
        "modes": sorted(TRAVEL_MODES),
        "quote_ready": True,
        "hold_ready": True,
        "reservation_ready": True,
        "supplier_confirmation_ready": True,
        "ticket_issuance_software_ready": True,
        "ticket_issuance_live_authorised": gate["authorised"],
        "ticket_issuance_verified": gate["verified"],
        "ticket_issuance_missing": gate["missing"],
        "ticket_issuance_evidence_store_reachable": gate["evidence_store_reachable"],
        "reuses_oap_supply_core": True,
        "duplicate_inventory_store": False,
        "raw_licence_evidence_required_in_chat": False,
        "raw_licence_evidence_exposed": False,
        "human_authority_final": True,
    }
