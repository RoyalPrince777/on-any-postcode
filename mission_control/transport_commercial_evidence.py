"""Founder-only commercial read model over the existing transport and SIKA stores.

No journal writes, fee changes, provider calls or settlement authority. A recorded
payment state is not independently reconciled cash or recognized revenue.
"""
from __future__ import annotations

import os
import re

from . import postgres_db

WINDOW_DAYS = 30
_EXPENSE_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,120}$")
_EXPENSE_TABLES = {
    "oap_sika_chart_accounts", "oap_sika_journals", "oap_sika_journal_lines",
}
_EXPENSE_QUERY = """
    SELECT a.currency,a.jurisdiction,COUNT(DISTINCT a.account_id),
           COUNT(l.journal_id),
           SUM(CASE WHEN l.side='debit' THEN l.amount
                    WHEN l.side='credit' THEN -l.amount END)*100,
           COUNT(*) FILTER (WHERE l.currency<>a.currency)
    FROM oap_sika_chart_accounts a
    LEFT JOIN (
        SELECT ln.account_id,ln.journal_id,ln.side,ln.amount,ln.currency
        FROM oap_sika_journal_lines ln
        JOIN oap_sika_journals j ON j.journal_id=ln.journal_id
        WHERE j.created_at>=CURRENT_TIMESTAMP-INTERVAL '30 days'
          AND j.created_at<=CURRENT_TIMESTAMP
    ) l ON l.account_id=a.account_id
    WHERE a.account_class='expense' AND a.account_id=ANY(%s)
    GROUP BY a.currency,a.jurisdiction
    ORDER BY a.currency,a.jurisdiction
    LIMIT 100
"""
_RECONCILIATION_QUERY = """
    SELECT COUNT(*) FILTER (WHERE state IN ('OPEN','IN_REVIEW')),
           COUNT(*) FILTER (WHERE state IN ('RESOLVED','CLOSED'))
    FROM oap_ride_reconciliation_cases
    WHERE created_at>=CURRENT_TIMESTAMP-INTERVAL '30 days'
      AND created_at<=CURRENT_TIMESTAMP
"""


def _expense_ids():
    raw = os.environ.get("OAP_TRANSPORT_DEDICATED_EXPENSE_ACCOUNTS", "").strip()
    if not raw or len(raw) > 8000:
        return ()
    ids = tuple(dict.fromkeys(part.strip() for part in raw.split(",")))
    return ids if len(ids) <= 50 and all(_EXPENSE_ID.fullmatch(item) for item in ids) else ()


def _expenses(connection, tables):
    ids = _expense_ids()
    if not ids or not _EXPENSE_TABLES <= tables:
        return None
    rows = connection.execute(_EXPENSE_QUERY, (list(ids),)).fetchall()
    if (not rows or len(rows) >= 100
            or sum(int(row[2]) for row in rows) != len(ids)
            or any(row[5] for row in rows)):
        return None
    return [
        {"currency": str(row[0]), "jurisdiction": str(row[1]),
         "account_count": int(row[2]), "posted_line_count": int(row[3]),
         "net_expense_minor": str(int(row[4])) if row[4] is not None else "0"}
        for row in rows
    ]

_INCOME_QUERY = _EXPENSE_QUERY.replace("a.account_class='expense'", "a.account_class='income'").replace(
    "l.side='debit' THEN l.amount", "l.side='credit' THEN l.amount"
).replace("l.side='credit' THEN -l.amount", "l.side='debit' THEN -l.amount")


def _income_ids():
    raw = os.environ.get("OAP_TRANSPORT_DEDICATED_INCOME_ACCOUNTS", "").strip()
    if not raw or len(raw) > 8000:
        return ()
    ids = tuple(dict.fromkeys(part.strip() for part in raw.split(",")))
    return ids if len(ids) <= 50 and all(_EXPENSE_ID.fullmatch(item) for item in ids) else ()


def _posted_income(connection, tables):
    ids = _income_ids()
    if not ids or not _EXPENSE_TABLES <= tables or set(ids).intersection(_expense_ids()):
        return None
    rows = connection.execute(_INCOME_QUERY, (list(ids),)).fetchall()
    if (not rows or len(rows) >= 100
            or sum(int(row[2]) for row in rows) != len(ids)
            or any(row[5] for row in rows)):
        return None
    return [
        {"currency": str(row[0]), "jurisdiction": str(row[1]),
         "account_count": int(row[2]), "posted_line_count": int(row[3]),
         "net_income_minor": str(int(row[4])) if row[4] is not None else "0"}
        for row in rows
    ]


def _posted_result(income, expenses):
    if income is None or expenses is None:
        return None
    costs = {(row["currency"], row["jurisdiction"]): row for row in expenses}
    receipts = {(row["currency"], row["jurisdiction"]): row for row in income}
    # No missing expense or revenue group is implicitly zero.
    if set(costs) != set(receipts):
        return None
    return [
        {"currency": key[0], "jurisdiction": key[1],
         "net_posted_income_minor": receipts[key]["net_income_minor"],
         "net_posted_expense_minor": costs[key]["net_expense_minor"],
         "net_posted_result_minor": str(
             int(receipts[key]["net_income_minor"]) - int(costs[key]["net_expense_minor"])
         ),
         "scope_complete": False, "settlement_verified": False}
        for key in sorted(costs)
    ]


TABLES = {
    "rules": {"oap_ride_split_rules"},
    "rides": {"oap_ride_receipts", "oap_ride_split_snapshots"},
    "suppliers": {"oap_supply_suppliers", "oap_supply_listings"},
    "reservations": {"oap_supply_reservations", "oap_supply_listings"},
    "commission_attribution": {"oap_supply_reservations", "oap_supply_listings", "oap_supply_suppliers"},
    "settlement_candidates": {
        "oap_ride_payment_bindings", "oap_ride_receipts",
        "oap_sika_payment_intents", "oap_sika_accounts",
        "oap_sika_payment_submission_evidence", "oap_commerce_provider_receipts",
        "oap_sika_journals", "oap_sika_journal_lines",
        "oap_sika_reconciliation_exceptions",
    },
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
    "commission_attribution": """
        SELECT r.supplier_id::text,r.currency,r.commission_state,COUNT(*),
               SUM(r.total_amount_minor)
        FROM oap_supply_reservations r
        JOIN oap_supply_listings l ON l.listing_id=r.listing_id AND l.supplier_id=r.supplier_id
        JOIN oap_supply_suppliers p ON p.supplier_id=r.supplier_id
        WHERE l.category IN ('transport','car_rental') AND r.state='CONFIRMED'
          AND p.state='CERTIFIED' AND p.commercial_terms_state='CERTIFIED'
          AND r.human_confirmed IS TRUE
          AND NULLIF(BTRIM(r.supplier_confirmation_reference),'') IS NOT NULL
          AND r.created_at>=CURRENT_TIMESTAMP-INTERVAL '30 days'
          AND r.created_at<=CURRENT_TIMESTAMP
        GROUP BY r.supplier_id,r.currency,r.commission_state
        ORDER BY r.supplier_id,r.currency,r.commission_state LIMIT 100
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
    "settlement_candidates": """
        WITH matched AS (
            SELECT p.payment_id,p.currency,p.amount,b.rider_identity_id,
                   p.provider_reference, e.provider_id,e.outcome,
                   e.provider_reference AS submission_reference,e.evidence_hash
            FROM oap_ride_payment_bindings b
            JOIN oap_ride_receipts r ON r.booking_id=b.booking_id
            JOIN oap_sika_payment_intents p ON p.payment_id=b.payment_id
            JOIN oap_sika_accounts a ON a.account_id=p.payer_account_id
            LEFT JOIN LATERAL (
                SELECT provider_id,outcome,provider_reference,evidence_hash
                FROM oap_sika_payment_submission_evidence
                WHERE payment_id=p.payment_id
                ORDER BY created_at DESC,evidence_id DESC LIMIT 1
            ) e ON TRUE
            WHERE a.owner_reference=b.rider_identity_id::text
              AND b.rider_identity_id=r.rider_identity_id
              AND p.amount*100=r.amount_minor AND p.currency=r.currency
              AND p.status='SETTLED'
              AND r.completed_at>=CURRENT_TIMESTAMP-INTERVAL '30 days'
              AND r.completed_at<=CURRENT_TIMESTAMP
        ), checked AS (
            SELECT m.*,
                EXISTS (
                    SELECT 1 FROM oap_commerce_provider_receipts w
                    WHERE w.kind='payment_webhook'
                      AND w.subject_id=m.payment_id
                      AND w.owner_identity_id=m.rider_identity_id
                      AND w.provider_id=m.provider_id
                      AND w.provider_reference=m.provider_reference
                      AND w.provider_state='SETTLED'
                      AND w.receipt_hash<>''
                      AND NOT EXISTS (
                          SELECT 1 FROM oap_commerce_provider_receipts newer
                          WHERE newer.subject_id=w.subject_id
                            AND newer.kind='payment_webhook'
                            AND (newer.created_at,newer.receipt_id)>(w.created_at,w.receipt_id)
                      )
                ) AS webhook_recorded,
                EXISTS (
                    SELECT 1 FROM oap_sika_journals j
                    JOIN oap_sika_journal_lines l ON l.journal_id=j.journal_id
                    WHERE j.reference='payment:'||m.payment_id
                      AND j.reversal_of IS NULL
                      AND NOT EXISTS (SELECT 1 FROM oap_sika_journals rev
                                      WHERE rev.reversal_of=j.journal_id)
                      AND NOT EXISTS (SELECT 1 FROM oap_sika_journals other
                                      WHERE other.reference=j.reference
                                        AND other.journal_id<>j.journal_id)
                    GROUP BY j.journal_id
                    HAVING COUNT(*)>=2
                       AND BOOL_AND(l.currency=m.currency)
                       AND SUM(CASE WHEN l.side='debit' THEN l.amount ELSE 0 END)=m.amount
                       AND SUM(CASE WHEN l.side='credit' THEN l.amount ELSE 0 END)=m.amount
                ) AS journal_matched,
                EXISTS (
                    SELECT 1 FROM oap_sika_reconciliation_exceptions x
                    WHERE x.payment_id=m.payment_id AND x.resolution_status IN ('OPEN','IN_REVIEW')
                ) AS open_exception
            FROM matched m
        )
        SELECT currency,COUNT(*),
               COUNT(*) FILTER (WHERE webhook_recorded),
               COUNT(*) FILTER (WHERE journal_matched),
               COUNT(*) FILTER (WHERE open_exception),
               COUNT(*) FILTER (WHERE webhook_recorded AND journal_matched
                 AND NOT open_exception AND outcome='ACCEPTED'
                 AND submission_reference=provider_reference AND evidence_hash<>'')
        FROM checked GROUP BY currency ORDER BY currency LIMIT 100
    """,
}

FIELDS = {
    "rules": ("driver_bps", "platform_bps", "count"),
    "rides": ("currency", "receipt_count", "priced_count", "gross_minor",
              "snapshot_count", "driver_projection_minor", "platform_projection_minor"),
    "suppliers": ("commission_bps", "service_fee_bps", "count"),
    "reservations": ("currency", "commission_state", "count", "booking_value_minor"),
    "commission_attribution": ("supplier_id", "currency", "commission_state", "count", "booking_value_minor"),
    "settlement_candidates": ("currency", "recorded_settled_count", "webhook_count",
                              "journal_match_count", "open_exception_count", "review_candidate_count"),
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
        "commission_receivable_minor": None,
        "commission_settled_minor": None,
        "commission_attribution_external_verified": False,
        "cost_source_connected": False,
        "attributed_expenses": None,
        "attributed_income": None,
        "posted_accounting_result": None,
        "expense_scope_complete": False,
        "reconciliation_cases": None,
        "signed_match_audit_count": None,
        "provider_readback_audit_count": None,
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
            result["attributed_expenses"] = _expenses(connection, tables)
            result["cost_source_connected"] = result["attributed_expenses"] is not None
            result["attributed_income"] = _posted_income(connection, tables)
            result["posted_accounting_result"] = _posted_result(
                result["attributed_income"], result["attributed_expenses"],
            )
            if "audit_events" in tables:
                row = connection.execute(
                    """SELECT COUNT(DISTINCT metadata->>'event_key') FROM audit_events
                       WHERE action='TRANSPORT_SIGNED_SETTLEMENT_MATCH_RECORDED'
                         AND metadata->>'callback_signature_verified'='true'
                         AND metadata->>'journal_matched'='true'
                         AND metadata->>'independent_settlement_verified'='false'"""
                ).fetchone()
                if row is not None:
                    result["signed_match_audit_count"] = int(row[0])
            if "audit_events" in tables:
                row = connection.execute(
                    """SELECT COUNT(DISTINCT metadata->>'payment_hash') FROM audit_events
                       WHERE action='TRANSPORT_PROVIDER_READBACK_MATCH_RECORDED'
                         AND metadata->>'provider_readback_observed'='true'
                         AND metadata->>'journal_matched'='true'
                         AND metadata->>'independent_settlement_verified'='false'"""
                ).fetchone()
                if row is not None:
                    result["provider_readback_audit_count"] = int(row[0])
            if "oap_ride_reconciliation_cases" in tables:
                row = connection.execute(_RECONCILIATION_QUERY).fetchone()
                if row is not None:
                    result["reconciliation_cases"] = {
                        "open_or_in_review": int(row[0]),
                        "resolved_or_closed": int(row[1]),
                    }
        result["state"] = "observed" if all(
            value is not None for value in result["groups"].values()
        ) else "partial"
    except Exception:  # noqa: BLE001 - fail closed without leaking database details.
        result["groups"] = {key: None for key in TABLES}
        result["attributed_expenses"] = None
        result["attributed_income"] = None
        result["posted_accounting_result"] = None
        result["cost_source_connected"] = False
        result["reconciliation_cases"] = None
        result["signed_match_audit_count"] = None
        result["provider_readback_audit_count"] = None
    return result
