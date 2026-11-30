"""Founder-only HRM/SMI receipt backend with durable Postgres preference.

The backend prefers an independent HRM Postgres database when configured and
falls back to local SQLite without pretending that the fallback is durable.
It records proof metadata only and grants no execution or approval authority.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import sqlite3
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

DEFAULT_DB_PATH = "/tmp/oap_smi_receipts.sqlite3"
ALLOWED_RECEIPT_KINDS = {
    "hrm_neon_evidence_receipt",
    "matrix_learning_receipt",
    "war_room_live_proof_receipt",
    "agent_tool_connection_receipt",
    "ecosystem_outcome_receipt",
    "behaviour_response_receipt",
    "behaviour_score_receipt",
    "behaviour_learning_receipt",
    "behaviour_step4_readiness_receipt",
    "studio_generation_receipt",
    "oap_lab_recovery_anchor",
    "interaction_surface_live_proof_receipt",
}

INTERACTION_SURFACE_IDS = frozenset({
    "voice",
    "vision",
    "face-up",
    "screen",
    "tools",
    "intelligence-selector",
    "runtime-controls",
})

INTERACTION_PROOF_VERSION = 1
INTERACTION_PROOF_KEY_ENV = "OAP_SMI_INTERACTION_PROOF_KEY"
INTERACTION_RELEASE_ID_ENV = "OAP_SMI_RELEASE_ID"


def _interaction_proof_key() -> str:
    return str(os.getenv(INTERACTION_PROOF_KEY_ENV) or "").strip()


def _interaction_release_id() -> str:
    return str(os.getenv(INTERACTION_RELEASE_ID_ENV) or "").strip()


def _interaction_proof_message(payload: dict[str, Any]) -> bytes:
    fields = {
        "proof_version": payload.get("proof_version"),
        "surface_id": payload.get("surface_id"),
        "evidence_class": payload.get("evidence_class"),
        "runtime_instance_id": payload.get("runtime_instance_id"),
        "interaction_id": payload.get("interaction_id"),
        "release_id": payload.get("release_id"),
        "status_code": payload.get("status_code"),
        "runtime_acknowledged": payload.get("runtime_acknowledged"),
        "interaction_completed": payload.get("interaction_completed"),
        "click_only_proof": payload.get("click_only_proof"),
        "execution_authority_expanded": payload.get("execution_authority_expanded"),
    }
    return json.dumps(
        fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def _interaction_proof_signature(payload: dict[str, Any], key: str) -> str:
    if not key:
        return ""
    return hmac.new(
        key.encode("utf-8"),
        _interaction_proof_message(payload),
        hashlib.sha256,
    ).hexdigest()


def _valid_interaction_proof_signature(payload: dict[str, Any]) -> bool:
    key = _interaction_proof_key()
    supplied = str(payload.get("proof_signature_sha256") or "").strip().lower()
    if not key or len(supplied) != 64:
        return False
    expected = _interaction_proof_signature(payload, key)
    return bool(expected and hmac.compare_digest(supplied, expected))


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _db_path() -> str:
    configured = os.getenv("OAP_SMI_RECEIPT_DB_PATH") or os.getenv("OAP_RECEIPT_DB_PATH")
    return configured or DEFAULT_DB_PATH


def _decode_b64(value: str) -> str:
    try:
        return base64.b64decode(value.encode("ascii"), validate=True).decode("utf-8").strip()
    except (ValueError, UnicodeError):
        return ""


def _hrm_database_url() -> str:
    direct = (
        os.getenv("OAP_HRM_DATABASE_URL")
        or os.getenv("OAP_SMI_HRM_DATABASE_URL")
        or ""
    ).strip()
    if direct:
        return direct
    encoded = (
        os.getenv("OAP_HRM_DATABASE_URL_B64")
        or os.getenv("OAP_SMI_HRM_DATABASE_URL_B64")
        or ""
    ).strip()
    return _decode_b64(encoded) if encoded else ""


def _ssl_database_url(url: str) -> str:
    clean = str(url or "").strip()
    if not clean or "sslmode=" in clean:
        return clean
    if clean.startswith(("postgres://", "postgresql://")):
        return clean + ("&sslmode=require" if "?" in clean else "?sslmode=require")
    return clean


def _connect_sqlite() -> sqlite3.Connection:
    db_path = _db_path()
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    return connection


def _init_sqlite_schema(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS smi_evidence_receipts (
            receipt_id TEXT PRIMARY KEY,
            receipt_kind TEXT NOT NULL,
            brain_part TEXT NOT NULL,
            gate INTEGER NOT NULL,
            command TEXT NOT NULL,
            signal TEXT NOT NULL,
            guardian TEXT NOT NULL,
            green_gate TEXT NOT NULL,
            founder_final TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_smi_receipts_part_gate ON smi_evidence_receipts(brain_part, gate)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_smi_receipts_kind ON smi_evidence_receipts(receipt_kind)"
    )
    connection.commit()


def _connect_postgres():
    import psycopg
    from psycopg.rows import dict_row

    url = _ssl_database_url(_hrm_database_url())
    if not url:
        raise RuntimeError("hrm_database_url_not_configured")
    return psycopg.connect(url, row_factory=dict_row)


def _init_postgres_schema(connection) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS smi_evidence_receipts (
                receipt_id TEXT PRIMARY KEY,
                receipt_kind TEXT NOT NULL,
                brain_part TEXT NOT NULL,
                gate INTEGER NOT NULL,
                command TEXT NOT NULL,
                signal TEXT NOT NULL,
                guardian TEXT NOT NULL,
                green_gate TEXT NOT NULL,
                founder_final TEXT NOT NULL,
                payload_json JSONB NOT NULL,
                created_at TIMESTAMPTZ NOT NULL
            )
            """
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_smi_receipts_part_gate ON smi_evidence_receipts(brain_part, gate)"
        )
        cursor.execute(
            "CREATE INDEX IF NOT EXISTS idx_smi_receipts_kind ON smi_evidence_receipts(receipt_kind)"
        )
    connection.commit()


def _normalise_payload(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        "brain_part": str(payload.get("brain_part") or "unknown"),
        "gate": int(payload.get("gate") or 0),
        "command": str(payload.get("command") or "war_room"),
        "signal": str(payload.get("signal") or "🟢"),
        "guardian": str(payload.get("guardian") or "required"),
        "green_gate": str(payload.get("green_gate") or "required"),
        "founder_final": str(payload.get("founder_final") or "required_for_full_green"),
        "safe_payload": dict(payload.get("safe_payload") or {}),
    }


def _base_result(kind: str, normalised: dict[str, Any], receipt_id: str, created_at: str) -> dict[str, Any]:
    return {
        "receipt_kind": kind,
        "receipt_id": receipt_id,
        "brain_part": normalised["brain_part"],
        "gate": normalised["gate"],
        "command": normalised["command"],
        "created_at": created_at,
        "neon_mirror": "not_required_for_independent_hrm_durability",
    }


def _write_postgres(kind: str, normalised: dict[str, Any], receipt_id: str, created_at: str, *, independent_readback: bool = False) -> dict[str, Any]:
    with _connect_postgres() as connection:
        if not independent_readback:
            # Normal receipts keep their existing initialization behavior.
            # A Recovery proof may write only to a previously prepared schema:
            # it must not CREATE TABLE / INDEX as a diagnostic side effect.
            _init_postgres_schema(connection)
        with connection.cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO smi_evidence_receipts (
                    receipt_id, receipt_kind, brain_part, gate, command, signal,
                    guardian, green_gate, founder_final, payload_json, created_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::timestamptz)
                """,
                (
                    receipt_id,
                    kind,
                    normalised["brain_part"],
                    normalised["gate"],
                    normalised["command"],
                    normalised["signal"],
                    normalised["guardian"],
                    normalised["green_gate"],
                    normalised["founder_final"],
                    json.dumps(normalised["safe_payload"], sort_keys=True),
                    created_at,
                ),
            )
        connection.commit()
        if not independent_readback:
            # Preserve the existing ordinary receipt flow. Recovery certification
            # requires the stronger separate-connection readback below.
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT receipt_id, receipt_kind FROM smi_evidence_receipts WHERE receipt_id = %s",
                    (receipt_id,),
                )
                row = cursor.fetchone()
    if independent_readback:
        # A new connection after the writer closed must see the committed row.
        # No schema initialization, second insert, or ephemeral fallback here.
        with _connect_postgres() as reader, reader.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute(
                "SELECT receipt_id, receipt_kind, payload_json FROM smi_evidence_receipts WHERE receipt_id = %s",
                (receipt_id,),
            )
            row = cursor.fetchone()
    read_back_ok = bool(row and row["receipt_id"] == receipt_id and row["receipt_kind"] == kind)
    if independent_readback:
        # Matching an ID and kind alone cannot detect a wrong/truncated payload.
        # JSONB is semantic data, so normalize its object rather than its
        # incidental textual serialization or key order.
        stored_payload = row.get("payload_json") if row else None
        if isinstance(stored_payload, str):
            stored_payload = json.loads(stored_payload)
        read_back_ok = bool(read_back_ok and stored_payload == normalised["safe_payload"])
    read_back_checksum_sha256 = (
        hashlib.sha256(
            json.dumps(
                {
                    "receipt_id": receipt_id,
                    "receipt_kind": kind,
                    "safe_payload": normalised["safe_payload"],
                },
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()
        if independent_readback and read_back_ok
        else None
    )
    return {
        **_base_result(kind, normalised, receipt_id, created_at),
        "read_back_checksum_sha256": read_back_checksum_sha256,
        "ok": read_back_ok,
        "status": "written_and_read_back" if read_back_ok else "write_failed_or_unreadable",
        "read_back_ok": read_back_ok,
        "backend": "independent_hrm_postgres",
        "durable": read_back_ok,
        "fallback_used": False,
    }


def _write_sqlite(kind: str, normalised: dict[str, Any], receipt_id: str, created_at: str, *, fallback_used: bool) -> dict[str, Any]:
    with _connect_sqlite() as connection:
        _init_sqlite_schema(connection)
        connection.execute(
            """
            INSERT INTO smi_evidence_receipts (
                receipt_id, receipt_kind, brain_part, gate, command, signal,
                guardian, green_gate, founder_final, payload_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                receipt_id,
                kind,
                normalised["brain_part"],
                normalised["gate"],
                normalised["command"],
                normalised["signal"],
                normalised["guardian"],
                normalised["green_gate"],
                normalised["founder_final"],
                json.dumps(normalised["safe_payload"], sort_keys=True),
                created_at,
            ),
        )
        connection.commit()
        row = connection.execute(
            "SELECT receipt_id, receipt_kind FROM smi_evidence_receipts WHERE receipt_id = ?",
            (receipt_id,),
        ).fetchone()
    read_back_ok = bool(row and row["receipt_id"] == receipt_id and row["receipt_kind"] == kind)
    return {
        **_base_result(kind, normalised, receipt_id, created_at),
        "ok": read_back_ok,
        "status": "written_and_read_back" if read_back_ok else "write_failed_or_unreadable",
        "read_back_ok": read_back_ok,
        "backend": "local_sqlite_receipt_store",
        "durable": False,
        "fallback_used": fallback_used,
    }


def latest_durable_button_proof() -> dict[str, Any]:
    """Read the latest durable post-ack SMI control proof without creating evidence."""

    if not _hrm_database_url():
        return {
            "proven": False,
            "reason": "durable_hrm_backend_not_configured",
            "receipt_id": None,
        }
    try:
        with _connect_postgres() as connection, connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute(
                """
                SELECT receipt_id, payload_json, created_at
                FROM smi_evidence_receipts
                WHERE receipt_kind = 'agent_tool_connection_receipt'
                  AND brain_part = 'smi_control_surface'
                  AND command = 'button_runtime_proof'
                ORDER BY created_at DESC
                LIMIT 1
                """
            )
            row = cursor.fetchone()
    except Exception:  # noqa: BLE001 - certification reads fail closed.
        return {
            "proven": False,
            "reason": "durable_button_proof_unavailable",
            "receipt_id": None,
        }
    if not row:
        return {
            "proven": False,
            "reason": "durable_button_proof_missing",
            "receipt_id": None,
        }
    payload = row.get("payload_json")
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError:
            payload = {}
    payload = payload if isinstance(payload, dict) else {}
    runtime_acknowledged = payload.get("runtime_acknowledged") is True
    click_only_proof = payload.get("click_only_proof") is True
    status_code = payload.get("status_code")
    try:
        status_ok = 200 <= int(status_code) < 400
    except (TypeError, ValueError):
        status_ok = False
    proven = bool(runtime_acknowledged and not click_only_proof and status_ok)
    return {
        "proven": proven,
        "reason": "durable_post_ack_button_proof" if proven else "button_proof_invalid",
        "receipt_id": row.get("receipt_id"),
        "created_at": str(row.get("created_at") or ""),
        "action_id": str(payload.get("action_id") or ""),
        "target": str(payload.get("target") or ""),
        "status_code": int(status_code) if status_ok else None,
        "runtime_acknowledged": runtime_acknowledged,
        "click_only_proof": click_only_proof,
        "durable": True,
    }


def latest_durable_interaction_surface_proofs() -> dict[str, dict[str, Any]]:
    """Read independently durable production proof for each non-chat interaction surface.

    This is a read-only certification input. Missing, malformed, SQLite-only or
    non-acknowledged evidence fails closed and cannot promote a surface.
    """

    proofs: dict[str, dict[str, Any]] = {}
    release_id = _interaction_release_id()
    if not _hrm_database_url() or not release_id or not _interaction_proof_key():
        return proofs
    try:
        with _connect_postgres() as connection, connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute(
                """
                SELECT DISTINCT ON (payload_json->>'surface_id')
                       receipt_id,payload_json,created_at
                FROM smi_evidence_receipts
                WHERE receipt_kind='interaction_surface_live_proof_receipt'
                ORDER BY payload_json->>'surface_id', created_at DESC
                """
            )
            rows = cursor.fetchall()
    except Exception:  # noqa: BLE001 - certification evidence must fail closed.
        return proofs

    for row in rows:
        payload = row.get("payload_json")
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except json.JSONDecodeError:
                continue
        if not isinstance(payload, dict):
            continue
        surface_id = str(payload.get("surface_id") or "").strip()
        if surface_id not in INTERACTION_SURFACE_IDS:
            continue
        status_code = payload.get("status_code")
        try:
            status_ok = 200 <= int(status_code) < 400
        except (TypeError, ValueError):
            status_ok = False
        proven = bool(
            payload.get("proof_version") == INTERACTION_PROOF_VERSION
            and payload.get("evidence_class") == "production_interaction"
            and str(payload.get("runtime_instance_id") or "").strip()
            and str(payload.get("interaction_id") or "").strip()
            and str(payload.get("release_id") or "").strip() == release_id
            and payload.get("runtime_acknowledged") is True
            and payload.get("interaction_completed") is True
            and payload.get("click_only_proof") is not True
            and payload.get("execution_authority_expanded") is not True
            and status_ok
            and _valid_interaction_proof_signature(payload)
        )
        if not proven:
            continue
        proofs[surface_id] = {
            "proven": True,
            "receipt_id": row.get("receipt_id"),
            "created_at": str(row.get("created_at") or ""),
            "source": "durable_interaction_surface_proof",
            "status_code": int(status_code),
            "runtime_acknowledged": True,
            "interaction_completed": True,
            "cryptographically_verified": True,
            "proof_version": INTERACTION_PROOF_VERSION,
            "release_id": release_id,
            "durable": True,
        }
    return proofs


def write_interaction_surface_live_proof(
    *,
    surface_id: str,
    runtime_instance_id: str,
    interaction_id: str,
    status_code: int,
    runtime_acknowledged: bool,
    interaction_completed: bool,
) -> dict[str, Any]:
    """Write one signed, release-bound interaction proof through the reserved producer."""

    surface = str(surface_id or "").strip()
    runtime_id = str(runtime_instance_id or "").strip()
    interaction = str(interaction_id or "").strip()
    release_id = _interaction_release_id()
    key = _interaction_proof_key()
    try:
        code = int(status_code)
    except (TypeError, ValueError):
        code = 0

    if (
        surface not in INTERACTION_SURFACE_IDS
        or not runtime_id
        or not interaction
        or not release_id
        or not key
        or runtime_acknowledged is not True
        or interaction_completed is not True
        or code < 200
        or code >= 400
    ):
        return {
            "ok": False,
            "status": "interaction_surface_proof_rejected",
            "receipt_kind": "interaction_surface_live_proof_receipt",
            "receipt_id": None,
            "read_back_ok": False,
            "durable": False,
            "fallback_used": False,
        }

    safe_payload = {
        "proof_version": INTERACTION_PROOF_VERSION,
        "surface_id": surface,
        "evidence_class": "production_interaction",
        "runtime_instance_id": runtime_id,
        "interaction_id": interaction,
        "release_id": release_id,
        "status_code": code,
        "runtime_acknowledged": True,
        "interaction_completed": True,
        "click_only_proof": False,
        "execution_authority_expanded": False,
    }
    safe_payload["proof_signature_sha256"] = _interaction_proof_signature(
        safe_payload, key
    )

    normalised = _normalise_payload(
        {
            "brain_part": "smi_interaction",
            "gate": 21,
            "command": "interaction_surface_runtime_proof",
            "signal": "🟣",
            "guardian": "signed_runtime_ack_required",
            "green_gate": "surface_only_not_whole_smi_green",
            "founder_final": "required_for_full_green",
            "safe_payload": safe_payload,
        }
    )
    receipt_id = f"smi-{uuid.uuid4().hex}"
    created_at = _now()
    if not _hrm_database_url():
        return {
            "ok": False,
            "status": "blocked_durable_hrm_unconfigured",
            "receipt_kind": "interaction_surface_live_proof_receipt",
            "receipt_id": None,
            "read_back_ok": False,
            "durable": False,
            "backend": "unconfigured",
            "fallback_used": False,
        }
    try:
        result = _write_postgres(
            "interaction_surface_live_proof_receipt",
            normalised,
            receipt_id,
            created_at,
            independent_readback=True,
        )
    except Exception:  # noqa: BLE001 - reserved producer must fail closed.
        return {
            "ok": False,
            "status": "durable_interaction_proof_unconfirmed",
            "receipt_kind": "interaction_surface_live_proof_receipt",
            "receipt_id": receipt_id,
            "read_back_ok": False,
            "durable": False,
            "backend": "independent_hrm_postgres",
            "fallback_used": False,
        }
    return result


def write_receipt(receipt_kind: str, payload: dict[str, Any], *, require_durable: bool = False) -> dict[str, Any]:
    """Write one bounded receipt; prefer independent durable Postgres."""

    kind = str(receipt_kind or "").strip()
    if kind not in ALLOWED_RECEIPT_KINDS:
        return {
            "ok": False,
            "status": "blocked_unknown_receipt_kind",
            "receipt_kind": kind,
            "receipt_id": None,
            "read_back_ok": False,
            "durable": False,
        }

    # Interaction certification proof is reserved for a separately governed
    # production producer. Generic callers cannot mint their own Green evidence.
    if kind == "interaction_surface_live_proof_receipt":
        return {
            "ok": False,
            "status": "blocked_reserved_interaction_proof_producer",
            "receipt_kind": kind,
            "receipt_id": None,
            "read_back_ok": False,
            "durable": False,
            "fallback_used": False,
        }

    # A generic caller cannot mint a stored Matrix review that the learning
    # verifier would interpret as a genuine War Room decision. A separate,
    # authenticated producer is required before this receipt class is writable.
    if (
        kind == "war_room_live_proof_receipt"
        and str(payload.get("command") or "").strip() == "matrix_review_outcome"
    ):
        return {
            "ok": False,
            "status": "blocked_reserved_matrix_review_producer",
            "receipt_kind": kind,
            "receipt_id": None,
            "read_back_ok": False,
            "durable": False,
            "fallback_used": False,
        }

    normalised = _normalise_payload(payload)
    receipt_id = f"smi-{uuid.uuid4().hex}"
    created_at = _now()
    if _hrm_database_url():
        try:
            if require_durable:
                return _write_postgres(
                    kind, normalised, receipt_id, created_at, independent_readback=True
                )
            return _write_postgres(kind, normalised, receipt_id, created_at)
        except Exception:  # noqa: BLE001 - no secret or driver error in proof response
            if require_durable:
                # A failed readback may follow a successful commit. Retain the
                # correlation ID for later reconciliation and DO NOT write a
                # misleading second proof into ephemeral SQLite.
                return {
                    "ok": False,
                    "status": "durable_commit_or_readback_unconfirmed",
                    "receipt_kind": kind,
                    "receipt_id": receipt_id,
                    "read_back_ok": False,
                    "durable": False,
                    "backend": "independent_hrm_postgres",
                    "fallback_used": False,
                }
            result = _write_sqlite(kind, normalised, receipt_id, created_at, fallback_used=True)
            result["primary_backend_error"] = "independent_hrm_postgres_unavailable"
            return result
    if require_durable:
        return {
            "ok": False,
            "status": "blocked_durable_hrm_unconfigured",
            "receipt_kind": kind,
            "receipt_id": None,
            "read_back_ok": False,
            "durable": False,
            "backend": "unconfigured",
            "fallback_used": False,
        }
    return _write_sqlite(kind, normalised, receipt_id, created_at, fallback_used=False)




def write_lab_recovery_anchor(payload: dict[str, Any]) -> dict[str, Any]:
    """Write one LAB recovery anchor only to a proven-separate durable HRM DB.

    This never initializes schema and never falls back to SQLite.
    """
    status = backend_configuration_status()
    if (
        not status.get("durable_backend_configured")
        or not status.get("hrm_host_sha256")
        or not status.get("main_host_sha256")
        or status["hrm_host_sha256"] == status["main_host_sha256"]
    ):
        return {
            "ok": False,
            "status": "blocked_independent_hrm_not_proven_separate",
            "receipt_kind": "oap_lab_recovery_anchor",
            "receipt_id": None,
            "read_back_ok": False,
            "durable": False,
            "fallback_used": False,
            "backend": "independent_hrm_postgres",
        }
    return write_receipt(
        "oap_lab_recovery_anchor",
        {
            "brain_part": "oap_lab",
            "gate": 21,
            "command": "lab_recovery_anchor",
            "signal": "🟣",
            "guardian": "required",
            "green_gate": "recovery_readback_required",
            "founder_final": "required_for_release",
            "safe_payload": dict(payload),
        },
        require_durable=True,
    )


def read_lab_recovery_anchor(
    *, owner_id: str, notebook_id: str, version: int | None = None,
) -> dict[str, Any]:
    """Read the newest matching LAB anchor from independent HRM Postgres.

    No schema initialization or fallback store is allowed on recovery reads.
    """
    status = backend_configuration_status()
    if (
        not status.get("durable_backend_configured")
        or not status.get("hrm_host_sha256")
        or not status.get("main_host_sha256")
        or status["hrm_host_sha256"] == status["main_host_sha256"]
    ):
        return {
            "ok": False,
            "status": "blocked_independent_hrm_not_proven_separate",
            "payload": None,
            "receipt_id": None,
        }
    try:
        with _connect_postgres() as connection, connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            params: list[Any] = [owner_id, notebook_id]
            version_filter = ""
            if version is not None:
                version_filter = " AND (payload_json->>'version')::int = %s"
                params.append(int(version))
            cursor.execute(
                f"""
                SELECT receipt_id,payload_json,created_at
                FROM smi_evidence_receipts
                WHERE receipt_kind='oap_lab_recovery_anchor'
                  AND payload_json->>'owner_id' = %s
                  AND payload_json->>'notebook_id' = %s
                  {version_filter}
                ORDER BY created_at DESC
                LIMIT 1
                """,
                tuple(params),
            )
            row = cursor.fetchone()
    except Exception:  # noqa: BLE001 - no storage details in recovery response
        return {
            "ok": False,
            "status": "independent_recovery_read_failed",
            "payload": None,
            "receipt_id": None,
        }
    if not row:
        return {
            "ok": False,
            "status": "independent_recovery_anchor_not_found",
            "payload": None,
            "receipt_id": None,
        }
    payload = row.get("payload_json")
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except ValueError:
            payload = None
    if not isinstance(payload, dict):
        return {
            "ok": False,
            "status": "independent_recovery_anchor_invalid",
            "payload": None,
            "receipt_id": row.get("receipt_id"),
        }
    return {
        "ok": True,
        "status": "independent_recovery_anchor_read",
        "payload": payload,
        "receipt_id": row.get("receipt_id"),
        "created_at": row.get("created_at"),
        "backend": "independent_hrm_postgres",
        "fallback_used": False,
    }


def verify_matrix_review_outcome(
    receipt_id: str, *, proposal_id: str, signal_id: str
) -> dict[str, Any]:
    """Read one independent HRM review row; never infer approval from a supplied ID.

    This checks stored evidence identity and declared review fields, not the
    independent reasoning ability of any specialist or external execution.
    """
    reference = str(receipt_id or "").strip()
    proposal = str(proposal_id or "").strip()
    signal = str(signal_id or "").strip()
    result: dict[str, Any] = {
        "verified": False,
        "receipt_id": reference,
        "source": "independent_hrm_postgres",
        "status": "review_unverified",
        "authority_granted": False,
        "actual_votes_proven": False,
    }
    if not reference or not proposal or not signal or not _hrm_database_url():
        return result
    try:
        with _connect_postgres() as connection, connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute(
                """SELECT receipt_id, receipt_kind, brain_part, command, payload_json
                   FROM smi_evidence_receipts WHERE receipt_id = %s""",
                (reference,),
            )
            row = cursor.fetchone()
    except Exception:  # noqa: BLE001 - no storage details in proof response
        return result
    if not row or row["receipt_id"] != reference:
        return result
    payload = row.get("payload_json")
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except ValueError:
            return result
    if not isinstance(payload, dict):
        return result
    valid = (
        row["receipt_kind"] == "war_room_live_proof_receipt"
        and row["brain_part"] == "matrix"
        and row["command"] == "matrix_review_outcome"
        and payload.get("proposal_id") == proposal
        and payload.get("signal_id") == signal
        and payload.get("review_mode") == "first_party_matrix_review"
        and payload.get("evidence_verified") is True
        and payload.get("reviewed") is True
        and payload.get("founder_approved") is True
        and payload.get("guardian_pass") is True
        and payload.get("green_gate_pass") is True
        and payload.get("execution_granted") is False
    )
    if valid:
        # Earlier receipts predate the generic-writer reservation. Matching
        # self-declared fields does not authenticate a legacy review producer.
        # Fail closed until a separately governed producer is registered.
        result["status"] = "matched_legacy_fields_producer_unattested"
    return result


def _latest_postgres(limit: int) -> tuple[dict[str, Any], ...]:
    with _connect_postgres() as connection, connection.cursor() as cursor:
        cursor.execute("SET TRANSACTION READ ONLY")
        cursor.execute(
            """
            SELECT receipt_id, receipt_kind, brain_part, gate, command, signal,
                   guardian, green_gate, founder_final, created_at
            FROM smi_evidence_receipts
            ORDER BY created_at DESC
            LIMIT %s
            """,
            (limit,),
        )
        rows = cursor.fetchall()
    return tuple(dict(row) for row in rows)


def _latest_sqlite(limit: int) -> tuple[dict[str, Any], ...]:
    # SQLite's normal connector and schema initializer create files/tables.
    # Status reads must never create either on a missing fallback store.
    with sqlite3.connect(Path(_db_path()).resolve().as_uri() + "?mode=ro", uri=True) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT receipt_id, receipt_kind, brain_part, gate, command, signal,
                   guardian, green_gate, founder_final, created_at
            FROM smi_evidence_receipts
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return tuple(dict(row) for row in rows)


def latest_receipts(limit: int = 20) -> dict[str, Any]:
    """Return recent receipt metadata without private payloads."""

    safe_limit = max(1, min(int(limit or 20), 100))
    backend = "local_sqlite_receipt_store"
    durable = False
    fallback_used = False
    if _hrm_database_url():
        try:
            rows = _latest_postgres(safe_limit)
            backend = "independent_hrm_postgres"
            durable = True
        except Exception:  # noqa: BLE001
            fallback_used = True
            try:
                rows = _latest_sqlite(safe_limit)
            except (sqlite3.Error, OSError):
                rows = ()
    else:
        try:
            rows = _latest_sqlite(safe_limit)
        except (sqlite3.Error, OSError):
            rows = ()
    return {
        "name": "SMI Evidence Receipts",
        "backend": backend,
        "durable": durable,
        "fallback_used": fallback_used,
        "count": len(rows),
        "receipts": rows,
        "neon_mirror": "optional_not_authoritative",
    }



def behaviour_progress(limit: int = 20) -> dict[str, Any]:
    """Return Founder-safe Behaviour protocol receipt progress and score trends."""
    safe_limit = max(1, min(int(limit or 20), 100))
    kinds = (
        "behaviour_response_receipt",
        "behaviour_score_receipt",
        "behaviour_learning_receipt",
        "behaviour_step4_readiness_receipt",
    )
    rows: list[dict[str, Any]] = []
    if _hrm_database_url():
        try:
            with _connect_postgres() as connection:
                _init_postgres_schema(connection)
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        SELECT receipt_kind, gate, command, green_gate, founder_final,
                               payload_json, created_at
                        FROM smi_evidence_receipts
                        WHERE receipt_kind = ANY(%s)
                        ORDER BY created_at DESC
                        LIMIT %s
                        """,
                        (list(kinds), safe_limit),
                    )
                    rows = [dict(row) for row in cursor.fetchall()]
        except Exception:  # noqa: BLE001
            rows = []

    present = {str(row.get("receipt_kind")) for row in rows}
    score_trend = []
    for row in rows:
        if row.get("receipt_kind") != "behaviour_score_receipt":
            continue
        payload = row.get("payload_json") or {}
        if isinstance(payload, str):
            try:
                payload = json.loads(payload)
            except json.JSONDecodeError:
                payload = {}
        score_trend.append(
            {
                "created_at": row.get("created_at"),
                "coverage_percentage": payload.get("coverage_percentage"),
                "measured_average_percentage": payload.get(
                    "measured_average_percentage"
                ),
                "overall_percentage": payload.get("overall_percentage"),
                "overall_evidence_state": payload.get("overall_evidence_state"),
            }
        )

    proven = 0
    if "behaviour_response_receipt" in present:
        proven = 25
    if "behaviour_score_receipt" in present:
        proven = 50
    if "behaviour_learning_receipt" in present:
        proven = 75
    step4_ready = "behaviour_step4_readiness_receipt" in present
    return {
        "protocol": "Behaviour Intelligence 4-step / 25% protocol",
        "proven_percentage": proven,
        "step4_readiness_receipt": step4_ready,
        "full_green": False,
        "founder_final": "waiting",
        "green_gate": "required",
        "score_trend": tuple(score_trend),
        "receipt_kinds_present": tuple(sorted(present)),
        "human_authority_final": True,
    }


def _configured_hrm_host_fingerprint() -> str | None:
    """Fingerprint only the actual receipt-writer host; never return its URL."""

    try:
        hostname = (urlsplit(_hrm_database_url()).hostname or "").lower().rstrip(".")
    except ValueError:
        return None
    if not hostname:
        return None
    return hashlib.sha256(hostname.encode("utf-8")).hexdigest()


def _configured_main_host_fingerprint() -> str | None:
    """Fingerprint the selected main writer host, not the unused primary URL."""

    from . import postgres_db

    try:
        hostname = (urlsplit(postgres_db._database_url()).hostname or "").lower().rstrip(".")
    except ValueError:
        return None
    if not hostname:
        return None
    return hashlib.sha256(hostname.encode("utf-8")).hexdigest()


def backend_configuration_status() -> dict[str, Any]:
    """Return configuration state without making a DB connection or leaking secrets."""

    from . import postgres_db

    durable_configured = bool(_hrm_database_url())
    return {
        "durable_backend_configured": durable_configured,
        "hrm_host_sha256": _configured_hrm_host_fingerprint(),
        "main_host_sha256": _configured_main_host_fingerprint(),
        "main_database_source": postgres_db.database_source(),
        "main_database_authority": postgres_db.database_authority(),
        "live_store_identity_proven": False,
        "preferred_backend": "independent_hrm_postgres" if durable_configured else "local_sqlite_receipt_store",
        "fallback_backend": "local_sqlite_receipt_store",
        "fallback_is_durable": False,
        "neon_required": False,
        "secret_values_exposed": False,
    }


def receipt_backend_status(*, require_durable: bool = False) -> dict[str, Any]:
    """Prove write/read readiness; Recovery POST must never use SQLite."""

    probe_payload = {
        "brain_part": "receipt_backend_probe",
        "gate": 5,
        "command": "backend_status",
        "signal": "🟢",
        "safe_payload": {"probe": True, "external_action": False},
    }
    if require_durable:
        # A probe has not passed the whole recovery gate even if this receipt
        # later commits. Never write a pre-certified green signal.
        probe_payload["signal"] = "🟣"
        probe = write_receipt(
            "hrm_neon_evidence_receipt", probe_payload, require_durable=True
        )
    else:
        probe = write_receipt("hrm_neon_evidence_receipt", probe_payload)
    durable_ready = bool(
        probe.get("ok")
        and probe.get("read_back_ok")
        and probe.get("durable")
        and not probe.get("fallback_used")
        and probe.get("backend") == "independent_hrm_postgres"
    )
    return {
        "name": "SMI Receipt Backend Status",
        "receipt_backend": probe["backend"],
        "write_read_proof": probe,
        "hrm_receipt_ready": durable_ready,
        "matrix_learning_receipt_ready": durable_ready,
        "ecosystem_outcome_receipt_ready": durable_ready,
        "independent_durable_hrm_ready": durable_ready,
        "neon_mirror_ready": False,
        "neon_mirror_reason": "Neon is optional as a mirror; independent HRM durability is authoritative when configured and proven.",
        "full_system_green": False,
        "locks": {
            "founder_only": True,
            "no_fake_green": True,
            "no_external_execution": True,
            "no_self_approval": True,
            "public_private_separation": True,
        },
    }


# Private civilian protection records use the existing HRM store, not a new
# database or a generic client-supplied proof producer.
_PROTECTION_KIND = "civilian_protection_event"
PROTECTION_CATEGORIES = ("security", "service_outage", "environmental_hazard", "civil_emergency")
PROTECTION_SEVERITIES = ("routine", "urgent")


def civilian_protection_inbox(owner_id: str) -> dict[str, Any]:
    """Read at most 50 recent incident reports and human acknowledgement states."""
    owner = str(uuid.UUID(owner_id))
    result = {"available": False, "incidents": (), "external_delivery": False}
    if not _hrm_database_url():
        return result
    try:
        with _connect_postgres() as connection, connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute(
                """
                SELECT r.payload_json->>'incident_id' AS incident_id,
                       r.payload_json->>'category' AS category,
                       r.payload_json->>'severity' AS severity,
                       r.receipt_id, r.created_at,
                       EXISTS (
                         SELECT 1 FROM smi_evidence_receipts e
                         WHERE e.receipt_kind = r.receipt_kind
                           AND e.payload_json->>'owner_id' = %s
                           AND e.payload_json->>'incident_id' = r.payload_json->>'incident_id'
                           AND e.command = 'acknowledge'
                       ) AS acknowledged,
                       EXISTS (
                         SELECT 1 FROM smi_evidence_receipts e
                         WHERE e.receipt_kind = r.receipt_kind
                           AND e.payload_json->>'owner_id' = %s
                           AND e.payload_json->>'incident_id' = r.payload_json->>'incident_id'
                           AND e.command = 'resolve_reported'
                       ) AS resolved_reported
                FROM smi_evidence_receipts r
                WHERE r.receipt_kind = %s AND r.command = 'report'
                  AND r.payload_json->>'owner_id' = %s
                ORDER BY r.created_at DESC, r.receipt_id DESC LIMIT 50
                """,
                (owner, owner, _PROTECTION_KIND, owner),
            )
            rows = cursor.fetchall()
    except Exception:  # noqa: BLE001 - do not expose database errors.
        return result
    return {**result, "available": True, "incidents": tuple(dict(row) for row in rows)}


def record_civilian_protection_event(
    owner_id: str, *, action: str, category: str = "", severity: str = "",
    incident_id: str = "",
) -> dict[str, Any]:
    """Write a bounded human report, acknowledgement or HRM recovery probe.

    No external delivery, automatic response or independent resolution claim.
    A durable write is mandatory; an unavailable store never yields success.
    """
    owner = str(uuid.UUID(owner_id))
    if action not in {"report", "acknowledge", "resolve_reported", "recovery_probe"}:
        raise ValueError("invalid_protection_action")
    payload: dict[str, Any] = {"owner_id": owner, "human_report": True}
    if action == "report":
        if category not in PROTECTION_CATEGORIES or severity not in PROTECTION_SEVERITIES:
            raise ValueError("invalid_protection_category_or_severity")
        payload.update(incident_id=str(uuid.uuid4()), category=category, severity=severity)
    elif action in {"acknowledge", "resolve_reported"}:
        incident = str(uuid.UUID(incident_id))
        if not _hrm_database_url():
            return {"ok": False, "status": "durable_store_unavailable"}
        try:
            with _connect_postgres() as connection, connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION READ ONLY")
                cursor.execute(
                    """
                    SELECT receipt_id FROM smi_evidence_receipts
                    WHERE receipt_kind = %s AND command = 'report'
                      AND payload_json->>'owner_id' = %s
                      AND payload_json->>'incident_id' = %s
                    LIMIT 1
                    """,
                    (_PROTECTION_KIND, owner, incident),
                )
                found = cursor.fetchone()
        except Exception:  # noqa: BLE001 - fail closed.
            return {"ok": False, "status": "durable_store_unavailable"}
        if not found:
            raise ValueError("incident_not_found")
        payload["incident_id"] = incident
    else:
        payload = {"owner_id": owner, "probe": True, "restoration_verified": False}
    if not _hrm_database_url():
        return {"ok": False, "status": "durable_store_unavailable"}
    receipt_id = f"smi-{uuid.uuid4().hex}"
    normalised = _normalise_payload({
        "brain_part": "civilian_protection",
        "command": action,
        "signal": "🟣",
        "guardian": "required",
        "green_gate": "not_certified",
        "founder_final": "required",
        "safe_payload": payload,
    })
    try:
        proof = _write_postgres(
            _PROTECTION_KIND, normalised, receipt_id, _now(), independent_readback=True,
        )
    except Exception:  # noqa: BLE001 - a commit may have occurred; do not retry blindly.
        return {"ok": False, "status": "commit_or_readback_unconfirmed", "receipt_id": receipt_id}
    verified = bool(
        proof.get("ok") and proof.get("read_back_ok") and proof.get("durable")
        and not proof.get("fallback_used") and proof.get("read_back_checksum_sha256")
    )
    return {
        "ok": verified,
        "status": "recorded_and_read_back" if verified else "commit_or_readback_unconfirmed",
        "receipt_id": receipt_id,
        "incident_id": payload.get("incident_id"),
        "read_back_checksum_sha256": proof.get("read_back_checksum_sha256") if verified else None,
        "restoration_verified": False,
        "external_delivery": False,
    }


def civilian_protection_restore_drill(owner_id: str) -> dict[str, Any]:
    """Restore an isolated temporary copy of the owner's bounded inbox projection.

    Never modifies production data or claims a production backup/restore.
    """
    snapshot = civilian_protection_inbox(owner_id)
    unavailable = {
        "ok": False, "isolated_restore_verified": False,
        "production_restoration_verified": False,
    }
    if not snapshot["available"]:
        return {**unavailable, "status": "durable_store_unavailable"}
    encoded = json.dumps(
        list(snapshot["incidents"]), sort_keys=True, default=str,
        separators=(",", ":"), ensure_ascii=False,
    )
    expected = hashlib.sha256(encoded.encode()).hexdigest()
    try:
        # Explicitly isolated, memory-only databases; no production destination.
        with sqlite3.connect(":memory:") as source, sqlite3.connect(":memory:") as restored:
            source.execute("CREATE TABLE snapshot (payload TEXT NOT NULL)")
            source.execute("INSERT INTO snapshot VALUES (?)", (encoded,))
            source.commit()
            source.backup(restored)
            readback = restored.execute("SELECT payload FROM snapshot").fetchall()
            integrity = restored.execute("PRAGMA integrity_check").fetchone()
        matches = (
            len(readback) == 1
            and hashlib.sha256(readback[0][0].encode()).hexdigest() == expected
            and integrity == ("ok",)
        )
    except (sqlite3.Error, OSError):
        return {**unavailable, "status": "isolated_restore_failed"}
    return {
        "ok": matches,
        "status": "isolated_restore_readback" if matches else "isolated_restore_mismatch",
        "isolated_restore_verified": matches,
        "production_restoration_verified": False,
        "records_checked": len(snapshot["incidents"]),
        "snapshot_sha256": expected if matches else None,
        "scope": "bounded incident inbox projection, memory only",
    }


def civilian_protection_restore_evidence(owner_id: str) -> dict[str, Any]:
    """Persist server-observed isolated recovery results, never client claims."""
    owner = str(uuid.UUID(owner_id))
    drill = civilian_protection_restore_drill(owner)
    result = {**drill, "durable_recovery_receipt": False, "receipt_id": None}
    if not drill["ok"] or not _hrm_database_url():
        return {**result, "ok": False}
    receipt_id = f"smi-{uuid.uuid4().hex}"
    payload = _normalise_payload({
        "brain_part": "civilian_protection",
        "command": "isolated_restore_drill",
        "signal": "🟣",
        "guardian": "required",
        "green_gate": "not_certified",
        "founder_final": "required",
        "safe_payload": {
            "owner_id": owner,
            "snapshot_sha256": drill["snapshot_sha256"],
            "records_checked": drill["records_checked"],
            "isolated_restore_verified": True,
            "production_restoration_verified": False,
        },
    })
    try:
        proof = _write_postgres(
            _PROTECTION_KIND, payload, receipt_id, _now(), independent_readback=True,
        )
    except Exception:  # noqa: BLE001 - retain correlation without a second write.
        return {
            **result, "ok": False, "receipt_id": receipt_id,
            "status": "restore_receipt_commit_or_readback_unconfirmed",
        }
    verified = bool(
        proof.get("ok") and proof.get("read_back_ok") and proof.get("durable")
        and not proof.get("fallback_used") and proof.get("read_back_checksum_sha256")
    )
    return {
        **result, "ok": verified, "receipt_id": receipt_id,
        "durable_recovery_receipt": verified,
        "status": "isolated_restore_receipt_verified" if verified else "restore_receipt_unconfirmed",
        "read_back_checksum_sha256": proof.get("read_back_checksum_sha256") if verified else None,
    }


def civilian_protection_mail_alert(
    owner_id: str, *, incident_id: str, verified_email: str,
) -> dict[str, Any]:
    """Send one explicitly requested, minimal alert to the verified Founder email.

    Reserve a durable intent before invoking the existing relay. Never retry an
    uncertain send, never accept an arbitrary recipient, and never claim inbox
    delivery or emergency-service dispatch.
    """
    from . import mail_outbound

    owner = str(uuid.UUID(owner_id))
    incident = str(uuid.UUID(incident_id))
    result = {
        "ok": False, "accepted_by_relay": False,
        "recipient_delivery_proven": False, "automatic_dispatch": False,
    }
    if not verified_email or not _hrm_database_url():
        return {**result, "status": "verified_email_or_hrm_unavailable"}
    mail = mail_outbound.status()
    if not (mail["send_enabled"] and mail["relay_configured"]):
        return {**result, "status": "mail_relay_unavailable"}
    inbox = civilian_protection_inbox(owner)
    if not inbox["available"]:
        return {**result, "status": "incident_inbox_unavailable"}
    if not any(
        item["incident_id"] == incident and not item["resolved_reported"]
        for item in inbox["incidents"]
    ):
        raise ValueError("active_incident_not_found")
    intent_id = "smi-" + uuid.uuid5(
        uuid.NAMESPACE_URL, f"oap:protection:mail:{owner}:{incident}",
    ).hex
    intent = _normalise_payload({
        "brain_part": "civilian_protection",
        "command": "mail_alert_intent",
        "signal": "🟣",
        "guardian": "required",
        "green_gate": "not_certified",
        "founder_final": "required",
        "safe_payload": {"owner_id": owner, "incident_id": incident, "human_requested": True},
    })
    try:
        proof = _write_postgres(
            _PROTECTION_KIND, intent, intent_id, _now(), independent_readback=True,
        )
    except Exception:  # noqa: BLE001 - duplicate or uncertain intent is never resent.
        return {**result, "status": "intent_exists_or_unconfirmed", "receipt_id": intent_id}
    if not (
        proof.get("ok") and proof.get("durable") and proof.get("read_back_ok")
        and not proof.get("fallback_used") and proof.get("read_back_checksum_sha256")
    ):
        return {**result, "status": "intent_unconfirmed", "receipt_id": intent_id}
    try:
        relay = mail_outbound.send(
            recipients=[verified_email],
            subject="OAP private protection notification",
            body="An incident requires your attention. Sign in to your private SMI dashboard to review it.",
        )
    except (ValueError, mail_outbound.MailUnavailable):
        return {**result, "status": "relay_failed_or_unconfirmed_no_retry", "receipt_id": intent_id}
    if relay.get("accepted_by_relay") is not True:
        return {**result, "status": "relay_unconfirmed_no_retry", "receipt_id": intent_id}
    outcome_id = f"smi-{uuid.uuid4().hex}"
    outcome = _normalise_payload({
        "brain_part": "civilian_protection",
        "command": "mail_alert_relay_accepted",
        "signal": "🟣",
        "guardian": "required",
        "green_gate": "not_certified",
        "founder_final": "required",
        "safe_payload": {
            "owner_id": owner, "incident_id": incident, "intent_id": intent_id,
            "accepted_by_relay": True, "recipient_delivery_proven": False,
            "message_id_sha256": hashlib.sha256(str(relay.get("message_id", "")).encode()).hexdigest(),
        },
    })
    try:
        receipt = _write_postgres(
            _PROTECTION_KIND, outcome, outcome_id, _now(), independent_readback=True,
        )
    except Exception:  # noqa: BLE001 - relay acceptance does not justify resending.
        receipt = {}
    durable = bool(
        receipt.get("ok") and receipt.get("read_back_ok") and receipt.get("durable")
        and not receipt.get("fallback_used") and receipt.get("read_back_checksum_sha256")
    )
    return {
        **result, "ok": durable, "accepted_by_relay": True,
        "status": "relay_accepted_receipt_verified" if durable else "relay_accepted_receipt_unconfirmed",
        "receipt_id": outcome_id, "intent_id": intent_id,
    }


def civilian_protection_recent_evidence(owner_id: str) -> dict[str, Any]:
    """Owner-scoped receipt readback; existence is not production certification."""
    owner = str(uuid.UUID(owner_id))
    empty = {"available": False, "receipts": {}, "production_verified": False}
    if not _hrm_database_url():
        return empty
    try:
        with _connect_postgres() as connection, connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute(
                """
                SELECT DISTINCT ON (command) command, receipt_id, created_at
                FROM smi_evidence_receipts
                WHERE receipt_kind = %s AND brain_part = 'civilian_protection'
                  AND payload_json->>'owner_id' = %s
                  AND command IN ('report','acknowledge','resolve_reported',
                    'recovery_probe','isolated_restore_drill','mail_alert_intent',
                    'mail_alert_relay_accepted')
                ORDER BY command, created_at DESC, receipt_id DESC
                """,
                (_PROTECTION_KIND, owner),
            )
            rows = cursor.fetchall()
    except Exception:  # noqa: BLE001 - read failure is unknown, not success.
        return empty
    return {
        **empty, "available": True,
        "receipts": {
            row["command"]: {
                "receipt_id": str(row["receipt_id"]),
                "recorded_at": str(row["created_at"]),
                "scope": "stored_hrm_record_not_production_certification",
            }
            for row in rows
        },
    }
