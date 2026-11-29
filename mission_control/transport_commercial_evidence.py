"""Founder-only commercial read model over the existing transport and SIKA stores.

No journal writes, fee changes, provider calls or settlement authority. A recorded
payment state is not independently reconciled cash or recognized revenue.
"""
from __future__ import annotations

from . import postgres_db

WINDOW_DAYS = 30
TABLES = {
    "rules": {"oap_ride_split_rules"},
    "rides": {"oap_ride_receipts", "oap_ride_split_snapshots"},
    "suppliers": {"oap_supply_suppliers", "oap_supply_listings"},
    "reservations": {"oap_supply_reservations", "oap_supply_listings"},
    "payments": {
        "oap_ride_payment_bindings", "oap_ride_receipts",
        "oap_sika_payment_intents", "oap_sika_accounts",
        "oap_sika_payment_submission_evidence",
    },
}

QUERIES = {
    "rules": """
        SELECT driver_basis_points,platform_basis_points,COUNT(*)
        FROM oap_ride_split_rules WHERE state='ACTIVE'
        GROUP BY driver_basis_points,platform_basis_points
        ORDER BY driver_basis_points LIMIT 10001
    """,
    "rides": """
        SELECT r.currency,COUNT(*),COUNT(r.amount_minor),
               SUM(r.amount_minor),
               COUNT(*) FILTER (WHERE s.rule_id IS NOT NULL
                 AND s.gross_amount_minor=r.amount_minor
                 AND s.driver_earnings_minor>=0 AND s.platform_amount_minor>=0
                 AND s.driver_earnings_minor+s.platform_amount_minor=r.amount_minor),
               SUM(s.driver_earnings_minor) FILTER (WHERE s.rule_id IS NOT NULL
                 AND s.gross_amount_minor=r.amount_minor
                 AND s.driver_earnings_minor>=0 AND s.platform_amount_minor>=0
                 AND s.driver_earnings_minor+s.platform_amount_minor=r.amount_minor),
               SUM(s.platform_amount_minor) FILTER (WHERE s.rule_id IS NOT NULL
                 AND s.gross_amount_minor=r.amount_minor
                 AND s.driver_earnings_minor>=0 AND s.platform_amount_minor>=0
                 AND s.driver_earnings_minor+s.platform_amount_minor=r.amount_minor)
        FROM oap_ride_receipts r
        LEFT JOIN oap_ride_split_snapshots s ON s.booking_id=r.booking_id
        WHERE r.completed_at>=CURRENT_TIMESTAMP-INTERVAL '30 days'
          AND r.completed_at<=CURRENT_TIMESTAMP
        GROUP BY r.currency ORDER BY r.currency LIMIT 100
    """,
    "suppliers": """
        SELECT p.commission_basis_points,p.service_fee_basis_points,COUNT(*)
        FROM oap_supply_suppliers p
        WHERE p.state='CERTIFIED' AND p.commercial_terms_state='CERTIFIED'
          AND EXISTS (SELECT 1 FROM oap_supply_listings l
            WHERE l.supplier_id=p.supplier_id AND l.state='ACTIVE'
              AND l.category IN ('transport','car_rental'))
        GROUP BY p.commission_basis_points,p.service_fee_basis_points
        ORDER BY p.commission_basis_points,p.service_fee_basis_points LIMIT 100
    """,
    "reservations": """
        SELECT r.currency,r.commission_state,COUNT(*),SUM(r.total_amount_minor)
        FROM oap_supply_reservations r JOIN oap_supply_listings l
          ON l.listing_id=r.listing_id
        WHERE l.category IN ('transport','car_rental') AND r.state='CONFIRMED'
          AND r.created_at>=CURRENT_TIMESTAMP-INTERVAL '30 days'
          AND r.created_at<=CURRENT_TIMESTAMP
        GROUP BY r.currency,r.commission_state ORDER BY r.currency,r.commission_state LIMIT 100
    """,
    "payments": """
        SELECT p.currency,COUNT(*),COUNT(*) FILTER (WHERE p.status='SETTLED'),
               COUNT(*) FILTER (WHERE p.status='SETTLED' AND EXISTS (
                 SELECT 1 FROM oap_sika_payment_submission_evidence e
                 WHERE e.payment_id=p.payment_id AND e.outcome='ACCEPTED'
                   AND e.provider_reference=p.provider_reference
                   AND e.evidence_hash<>''
               ))
        FROM oap_ride_payment_bindings b
        JOIN oap_ride_receipts r ON r.booking_id=b.booking_id
        JOIN oap_sika_payment_intents p ON p.payment_id=b.payment_id
        JOIN oap_sika_accounts a ON a.account_id=p.payer_account_id
        WHERE a.owner_reference=b.rider_identity_id::text
          AND b.rider_identity_id=r.rider_identity_id
          AND p.amount*100=r.amount_minor AND p.currency=r.currency
          AND r.completed_at>=CURRENT_TIMESTAMP-INTERVAL '30 days'
          AND r.completed_at<=CURRENT_TIMESTAMP
        GROUP BY p.currency ORDER BY p.currency LIMIT 100
    """,
}

FIELDS = {
    "rules": ("driver_bps", "platform_bps", "count"),
    "rides": ("currency", "receipt_count", "priced_count", "gross_minor",
              "snapshot_count", "driver_projection_minor", "platform_projection_minor"),
    "suppliers": ("commission_bps", "service_fee_bps", "count"),
    "reservations": ("currency", "commission_state", "count", "booking_value_minor"),
    "payments": ("currency", "matched_binding_count", "recorded_settled_count",
                 "settled_with_submission_reference_count"),
}


def _group(key, rows):
    # Keep integer money exact even when serialized to browser JSON.
    return [
        {field: (str(value) if field.endswith("_minor") and value is not None else value)
         for field, value in zip(FIELDS[key], row, strict=True)}
        for row in rows
    ]


def snapshot():
    result = {
        "window_days": WINDOW_DAYS,
        "groups": {key: None for key in TABLES},
        "operating_cost_minor": None,
        "independently_settled_minor": None,
        "actual_profit_minor": None,
        "cost_source_connected": False,
        "external_settlement_verified": False,
        "money_moved": False,
        "founder_final": True,
        "state": "unavailable",
    }
    if not postgres_db.configured():
        return result
    try:
        with postgres_db.connect(readonly=True) as connection:
            connection.execute("SET LOCAL statement_timeout = '1200ms'")
            tables = {str(row[0]) for row in connection.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema='public'"
            ).fetchall()}
            for key, required in TABLES.items():
                if required <= tables:
                    rows = connection.execute(QUERIES[key]).fetchall()
                    # A capped result is not a full total. Keep the whole section unknown.
                    cap = 10001 if key == "rules" else 100
                    if len(rows) < cap:
                        result["groups"][key] = _group(key, rows)
        result["state"] = "observed" if all(
            value is not None for value in result["groups"].values()
        ) else "partial"
    except Exception:  # noqa: BLE001 - fail closed without leaking database details.
        result["groups"] = {key: None for key in TABLES}
    return result
