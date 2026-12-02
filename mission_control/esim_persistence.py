"""Persistence boundary for governed eSIM lifecycle records.

No migration or write occurs at import time. Callers must explicitly initialize schema
through an approved database workflow before attaching this repository to the runtime.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any

SCHEMA_VERSION = "0004_esim_backend_receipt_claims"
SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS oap_esim_requests (
        request_id TEXT PRIMARY KEY,
        subject_id TEXT NOT NULL,
        purpose TEXT NOT NULL,
        state TEXT NOT NULL CHECK (
            state IN ('requested','approved','provisioning','available','registered','active','suspended','revoked','failed')
        ),
        approved_by TEXT,
        provider_name TEXT,
        provider_profile_id TEXT,
        last_error TEXT,
        created_at TIMESTAMPTZ NOT NULL,
        updated_at TIMESTAMPTZ NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS oap_esim_events (
        event_seq BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        request_id TEXT NOT NULL REFERENCES oap_esim_requests(request_id) ON DELETE CASCADE,
        event TEXT NOT NULL,
        state TEXT NOT NULL,
        actor TEXT,
        provider TEXT,
        recorded_at TIMESTAMPTZ NOT NULL,
        metadata JSONB NOT NULL DEFAULT '{}'::jsonb
    )""",
    """CREATE TABLE IF NOT EXISTS oap_esim_evidence_claims (
        evidence_hash TEXT PRIMARY KEY,
        request_id TEXT NOT NULL REFERENCES oap_esim_requests(request_id) ON DELETE CASCADE,
        claimed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE TABLE IF NOT EXISTS oap_esim_backend_receipt_claims (
        receipt_hash TEXT PRIMARY KEY,
        claimed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""",
    """CREATE INDEX IF NOT EXISTS ix_oap_esim_events_request
        ON oap_esim_events(request_id, event_seq)""",
    """ALTER TABLE oap_esim_requests
        DROP CONSTRAINT IF EXISTS oap_esim_requests_state_check""",
    """ALTER TABLE oap_esim_requests
        ADD CONSTRAINT oap_esim_requests_state_check CHECK (
            state IN ('requested','approved','provisioning','available','registered','active','suspended','revoked','failed')
        )""",
)


class EsimRepository:
    """Small repository using an injected database connection factory."""

    def __init__(self, connect: Callable[[], Any]) -> None:
        self._connect = connect

    def _validate_request(self, item: dict[str, Any]) -> None:
        required = {"request_id", "subject_id", "purpose", "state", "created_at", "updated_at"}
        if not required.issubset(item):
            raise ValueError("invalid_esim_record")

    def _write_request(self, cursor: Any, item: dict[str, Any]) -> None:
        self._validate_request(item)
        cursor.execute(
                """INSERT INTO oap_esim_requests (
                    request_id, subject_id, purpose, state, approved_by, provider_name,
                    provider_profile_id, last_error, created_at, updated_at
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (request_id) DO UPDATE SET
                    subject_id=EXCLUDED.subject_id,
                    purpose=EXCLUDED.purpose,
                    state=EXCLUDED.state,
                    approved_by=EXCLUDED.approved_by,
                    provider_name=EXCLUDED.provider_name,
                    provider_profile_id=EXCLUDED.provider_profile_id,
                    last_error=EXCLUDED.last_error,
                    updated_at=EXCLUDED.updated_at""",
                (
                    item["request_id"],
                    item["subject_id"],
                    item["purpose"],
                    item["state"],
                    item.get("approved_by"),
                    item.get("provider_name"),
                    item.get("provider_profile_id"),
                    item.get("last_error"),
                    item["created_at"],
                    item["updated_at"],
                ),
            )

    def save_request(self, item: dict[str, Any]) -> None:
        with self._connect() as connection, connection.cursor() as cursor:
            self._write_request(cursor, item)
            connection.commit()

    def _event_metadata(self, event: dict[str, Any]) -> dict[str, Any]:
        if not event.get("request_id") or not event.get("event") or not event.get("state"):
            raise ValueError("invalid_esim_event")
        return {
            key: value
            for key, value in event.items()
            if key not in {"request_id", "event", "state", "actor", "provider", "recorded_at"}
        }

    def _write_event(self, cursor: Any, event: dict[str, Any]) -> None:
        metadata = self._event_metadata(event)
        cursor.execute(
                """INSERT INTO oap_esim_events
                    (request_id,event,state,actor,provider,recorded_at,metadata)
                    VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb)""",
                (
                    event["request_id"],
                    event["event"],
                    event["state"],
                    event.get("actor"),
                    event.get("provider"),
                    event["recorded_at"],
                    json.dumps(metadata, separators=(",", ":"), sort_keys=True),
                ),
            )

    def append_event(self, event: dict[str, Any]) -> None:
        with self._connect() as connection, connection.cursor() as cursor:
            self._write_event(cursor, event)
            connection.commit()

    def save_with_event(self, item: dict[str, Any], event: dict[str, Any]) -> None:
        """Commit lifecycle state and Chronicle event atomically."""
        if str(item.get("request_id") or "") != str(event.get("request_id") or ""):
            raise ValueError("esim_request_event_mismatch")
        with self._connect() as connection, connection.cursor() as cursor:
            try:
                self._write_request(cursor, item)
                if event.get("event") == "registered":
                    evidence_id = str(event.get("evidence_id") or "").strip()
                    if not evidence_id:
                        raise RuntimeError("network_evidence_missing")
                    evidence_hash = hashlib.sha256(evidence_id.encode("utf-8")).hexdigest()
                    cursor.execute(
                        """INSERT INTO oap_esim_evidence_claims
                           (evidence_hash, request_id) VALUES (%s, %s)
                           ON CONFLICT (evidence_hash) DO NOTHING
                           RETURNING evidence_hash""",
                        (evidence_hash, item["request_id"]),
                    )
                    if cursor.fetchone() is None:
                        raise RuntimeError("network_evidence_already_used")
                self._write_event(cursor, event)
                connection.commit()
            except Exception:
                connection.rollback()
                raise

    def claim_backend_receipt(self, receipt_id: str) -> None:
        """Persist a globally single-use authenticated backend receipt."""
        if not isinstance(receipt_id, str) or not receipt_id.strip():
            raise ValueError("backend_receipt_id_required")
        digest = hashlib.sha256(receipt_id.strip().encode("utf-8")).hexdigest()
        with self._connect() as connection, connection.cursor() as cursor:
            try:
                cursor.execute(
                    """INSERT INTO oap_esim_backend_receipt_claims (receipt_hash)
                       VALUES (%s) ON CONFLICT (receipt_hash) DO NOTHING
                       RETURNING receipt_hash""",
                    (digest,),
                )
                if cursor.fetchone() is None:
                    raise RuntimeError("backend_receipt_already_used")
                connection.commit()
            except Exception:
                connection.rollback()
                raise

    def get_request(self, request_id: str) -> dict[str, Any] | None:
        with self._connect() as connection, connection.cursor() as cursor:
            cursor.execute(
                """SELECT request_id,subject_id,purpose,state,approved_by,provider_name,
                          provider_profile_id,last_error,created_at,updated_at
                   FROM oap_esim_requests WHERE request_id=%s""",
                (request_id,),
            )
            row = cursor.fetchone()
        if row is None:
            return None
        keys = (
            "request_id",
            "subject_id",
            "purpose",
            "state",
            "approved_by",
            "provider_name",
            "provider_profile_id",
            "last_error",
            "created_at",
            "updated_at",
        )
        return dict(zip(keys, row, strict=True))

    def list_events(self, request_id: str) -> list[dict[str, Any]]:
        with self._connect() as connection, connection.cursor() as cursor:
            cursor.execute(
                """SELECT event,state,actor,provider,recorded_at,metadata
                   FROM oap_esim_events WHERE request_id=%s ORDER BY event_seq""",
                (request_id,),
            )
            rows = cursor.fetchall()
        return [
            {
                "request_id": request_id,
                "event": row[0],
                "state": row[1],
                "actor": row[2],
                "provider": row[3],
                "recorded_at": row[4],
                **(row[5] or {}),
            }
            for row in rows
        ]


def schema_status(connect: Callable[[], Any]) -> dict[str, Any]:
    """Return redacted eSIM schema readiness without mutating the database."""
    required = {"oap_esim_requests", "oap_esim_events", "oap_esim_evidence_claims", "oap_esim_backend_receipt_claims"}
    try:
        with connect(readonly=True) as connection:
            rows = connection.execute(
                """SELECT table_name FROM information_schema.tables
                   WHERE table_schema = 'public'
                     AND table_name IN ('oap_esim_requests','oap_esim_events','oap_esim_evidence_claims','oap_esim_backend_receipt_claims')"""
            ).fetchall()
        tables = {str(row[0]) for row in rows}
        return {
            "schema_version": SCHEMA_VERSION,
            "schema_ready": required <= tables,
            "missing_tables": sorted(required - tables),
            "error": None,
        }
    except Exception:  # noqa: BLE001 - redact database details.
        return {
            "schema_version": SCHEMA_VERSION,
            "schema_ready": False,
            "missing_tables": sorted(required),
            "error": "database_unavailable",
        }


def init_schema(
    connect: Callable[..., Any],
    *,
    dry_run: bool = False,
    assume_yes: bool = False,
) -> dict[str, Any]:
    """Apply only the eSIM schema after explicit human-authorized invocation."""
    if not assume_yes:
        raise RuntimeError("Explicit human approval required: pass --yes")
    if dry_run:
        return {
            **schema_status(connect),
            "dry_run": True,
            "would_apply": list(SCHEMA_STATEMENTS),
        }

    with connect() as connection:
        try:
            connection.execute("SELECT pg_advisory_xact_lock(%s)", (24680259,))
            for statement in SCHEMA_STATEMENTS:
                connection.execute(statement)
            connection.commit()
        except Exception:
            connection.rollback()
            raise

    status = schema_status(connect)
    if not status["schema_ready"]:
        raise RuntimeError("eSIM migration completed without a ready schema")
    return status
