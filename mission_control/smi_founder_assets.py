"""Founder-only durable asset index for Personal SMI.

This index records secret-safe metadata about chat attachments and generated media so
Saved Work can reference what was used without retaining raw attachment bytes. Raw
media storage remains a separate, explicitly governed capability.

No migration runs at import time.
"""
from __future__ import annotations

import base64
import fcntl
import hashlib
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from cryptography.fernet import Fernet, InvalidToken

from . import postgres_db, studio_media_backend

ASSET_MIGRATION_VERSION = "0010_smi_founder_asset_index"
ASSET_REVISION = "2026-09-18-v1"
ASSET_TABLE = "smi_founder_assets"

ASSET_SCHEMA_STATEMENTS = (
    """CREATE TABLE IF NOT EXISTS smi_founder_assets (
        asset_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        identity_id UUID NOT NULL REFERENCES oap_identities(identity_id)
            ON DELETE CASCADE,
        conversation_id UUID NOT NULL REFERENCES smi_conversations(conversation_id)
            ON DELETE CASCADE,
        request_id UUID NOT NULL,
        source TEXT NOT NULL DEFAULT 'chat_attachment'
            CHECK (source IN ('chat_attachment','chat_image','studio_generation')),
        asset_kind TEXT NOT NULL
            CHECK (asset_kind IN ('image','audio','video','document','studio_image','studio_video')),
        filename TEXT NOT NULL,
        mime_type TEXT NOT NULL DEFAULT '',
        content_sha256 TEXT NOT NULL CHECK (length(content_sha256)=64),
        frame_count INTEGER NOT NULL DEFAULT 0 CHECK (frame_count BETWEEN 0 AND 16),
        raw_content_retained BOOLEAN NOT NULL DEFAULT FALSE
            CHECK (raw_content_retained=FALSE),
        created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(identity_id,request_id,source,content_sha256))""",
    """CREATE INDEX IF NOT EXISTS ix_smi_founder_assets_identity_created
        ON smi_founder_assets(identity_id,created_at DESC)""",
    """CREATE INDEX IF NOT EXISTS ix_smi_founder_assets_conversation
        ON smi_founder_assets(identity_id,conversation_id,created_at DESC)""",
)
ASSET_MIGRATION_CHECKSUM = hashlib.sha256(
    "\n".join(ASSET_SCHEMA_STATEMENTS).encode()
).hexdigest()

_IMAGE_DATA = re.compile(
    r"^data:(image/(?:png|jpeg|webp|gif));base64,([A-Za-z0-9+/=]+)$",
    re.IGNORECASE,
)


def _uuid(value: object, name: str) -> str:
    try:
        return str(UUID(str(value)))
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValueError(f"invalid_{name}") from exc


def schema_status() -> dict[str, Any]:
    result: dict[str, Any] = {
        "component": "SMI Founder Asset Index",
        "revision": ASSET_REVISION,
        "migration": ASSET_MIGRATION_VERSION,
        "checksum": ASSET_MIGRATION_CHECKSUM,
        "schema_ready": False,
        "table_ready": False,
        "asset_count": 0,
        "studio_generated_asset_count": 0,
        "raw_content_retained": False,
        "error": None,
    }
    if not postgres_db.postgres_status().get("initialized"):
        result["error"] = "base_postgres_not_ready"
        return result
    try:
        with postgres_db.connect(readonly=True) as connection:
            table = connection.execute(
                """SELECT 1 FROM information_schema.tables
                   WHERE table_schema='public' AND table_name=%s""",
                (ASSET_TABLE,),
            ).fetchone()
            result["table_ready"] = table is not None
            if table is None:
                result["error"] = "founder_asset_schema_pending"
                return result
            migration = connection.execute(
                "SELECT checksum FROM oap_schema_migrations WHERE version=%s",
                (ASSET_MIGRATION_VERSION,),
            ).fetchone()
            if migration is None or str(migration[0]) != ASSET_MIGRATION_CHECKSUM:
                result["error"] = "founder_asset_migration_not_verified"
                return result
            count = connection.execute(
                "SELECT COUNT(*) FROM smi_founder_assets"
            ).fetchone()
            generated = connection.execute(
                "SELECT COUNT(*) FROM smi_founder_assets WHERE source='studio_generation'"
            ).fetchone()
            result["asset_count"] = int(count[0] if count else 0)
            result["studio_generated_asset_count"] = int(generated[0] if generated else 0)
            result["schema_ready"] = True
            return result
    except Exception:  # noqa: BLE001 - readiness must fail closed.
        result["error"] = "founder_asset_store_unavailable"
        return result


def init_schema(*, assume_yes: bool = False, dry_run: bool = False) -> dict[str, Any]:
    if not assume_yes:
        raise RuntimeError("Explicit human approval required: pass --yes")
    if dry_run:
        return {
            "dry_run": True,
            "migration": ASSET_MIGRATION_VERSION,
            "checksum": ASSET_MIGRATION_CHECKSUM,
            "tables": 1,
            "raw_content_retained": False,
        }
    with postgres_db.connect() as connection:
        connection.execute("SELECT pg_advisory_xact_lock(%s)", (25800010,))
        row = connection.execute(
            "SELECT checksum FROM oap_schema_migrations WHERE version=%s",
            (ASSET_MIGRATION_VERSION,),
        ).fetchone()
        if row is not None and str(row[0]) != ASSET_MIGRATION_CHECKSUM:
            raise RuntimeError("Applied Founder asset migration checksum mismatch")
        if row is None:
            for statement in ASSET_SCHEMA_STATEMENTS:
                connection.execute(statement)
            connection.execute(
                "INSERT INTO oap_schema_migrations(version,checksum) VALUES (%s,%s)",
                (ASSET_MIGRATION_VERSION, ASSET_MIGRATION_CHECKSUM),
            )
        connection.commit()
    return schema_status()


def _table_available(connection: object) -> bool:
    row = connection.execute(
        """SELECT 1 FROM information_schema.tables
           WHERE table_schema='public' AND table_name=%s""",
        (ASSET_TABLE,),
    ).fetchone()
    return row is not None


def _image_meta(image_data: str, request_id: str) -> dict[str, Any] | None:
    match = _IMAGE_DATA.fullmatch(str(image_data or ""))
    if not match:
        return None
    mime = match.group(1).lower()
    digest = hashlib.sha256(str(image_data).encode()).hexdigest()
    suffix = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "image/gif": "gif"}[mime]
    return {
        "source": "chat_image",
        "kind": "image",
        "filename": f"smi-image-{request_id[:8]}.{suffix}",
        "mime": mime,
        "sha256": digest,
        "frame_count": 0,
    }


def record_chat_assets(
    connection: object,
    *,
    identity_id: object,
    conversation_id: object,
    request_id: object,
    image_data: object = "",
    media: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Index attachment metadata inside the same chat transaction.

    If the optional asset schema has not been applied yet, chat remains available
    and the result truthfully reports that indexing was skipped.
    """
    identity = _uuid(identity_id, "identity_id")
    conversation = _uuid(conversation_id, "conversation_id")
    request_value = _uuid(request_id, "request_id")
    if not _table_available(connection):
        return {
            "indexed": False,
            "asset_count": 0,
            "reason": "founder_asset_schema_pending",
            "raw_content_retained": False,
        }

    candidates: list[dict[str, Any]] = []
    image = _image_meta(str(image_data or ""), request_value)
    if image:
        candidates.append(image)

    media = media or {}
    if media.get("kind") and media.get("sha256"):
        candidates.append(
            {
                "source": "chat_attachment",
                "kind": str(media.get("kind")),
                "filename": str(media.get("filename") or "attachment")[:120],
                "mime": str(media.get("mime") or "")[:120],
                "sha256": str(media.get("sha256")),
                "frame_count": int(media.get("frame_count") or 0),
            }
        )

    asset_ids: list[str] = []
    for item in candidates:
        row = connection.execute(
            """INSERT INTO smi_founder_assets
               (identity_id,conversation_id,request_id,source,asset_kind,filename,
                mime_type,content_sha256,frame_count,raw_content_retained)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,FALSE)
               ON CONFLICT (identity_id,request_id,source,content_sha256)
               DO UPDATE SET filename=EXCLUDED.filename
               RETURNING asset_id""",
            (
                identity,
                conversation,
                request_value,
                item["source"],
                item["kind"],
                item["filename"],
                item["mime"],
                item["sha256"],
                item["frame_count"],
            ),
        ).fetchone()
        if row:
            asset_ids.append(str(row[0]))
    return {
        "indexed": bool(asset_ids),
        "asset_count": len(asset_ids),
        "asset_ids": tuple(asset_ids),
        "raw_content_retained": False,
    }



def record_studio_image_artifact(
    connection: object,
    *,
    identity_id: object,
    conversation_id: object,
    request_id: object,
    b64_json: object,
    mime_type: object = "image/png",
) -> dict[str, Any]:
    """Index one proven Studio image without retaining raw generated media."""
    identity = _uuid(identity_id, "identity_id")
    conversation = _uuid(conversation_id, "conversation_id")
    request_value = _uuid(request_id, "request_id")
    if not _table_available(connection):
        return {
            "indexed": False,
            "asset_count": 0,
            "reason": "founder_asset_schema_pending",
            "raw_content_retained": False,
        }
    owner = connection.execute(
        """SELECT 1 FROM smi_conversations
           WHERE conversation_id=%s AND identity_id=%s""",
        (conversation, identity),
    ).fetchone()
    if owner is None:
        raise ValueError("studio_conversation_not_owned")
    encoded = str(b64_json or "").strip()
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError("studio_image_artifact_invalid") from exc
    if not raw or len(raw) > 20 * 1024 * 1024:
        raise ValueError("studio_image_artifact_invalid")
    mime = str(mime_type or "image/png").strip().lower()
    if mime not in {"image/png", "image/jpeg", "image/webp"}:
        raise ValueError("studio_image_artifact_type_unsupported")
    suffix = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}[mime]
    digest = hashlib.sha256(raw).hexdigest()
    row = connection.execute(
        """INSERT INTO smi_founder_assets
           (identity_id,conversation_id,request_id,source,asset_kind,filename,
            mime_type,content_sha256,frame_count,raw_content_retained)
           VALUES (%s,%s,%s,'studio_generation','studio_image',%s,%s,%s,0,FALSE)
           ON CONFLICT (identity_id,request_id,source,content_sha256)
           DO UPDATE SET filename=EXCLUDED.filename
           RETURNING asset_id""",
        (
            identity,
            conversation,
            request_value,
            f"oap-studio-{request_value[:8]}.{suffix}",
            mime,
            digest,
        ),
    ).fetchone()
    return {
        "indexed": bool(row),
        "asset_count": 1 if row else 0,
        "asset_ids": (str(row[0]),) if row else (),
        "sha256": digest,
        "kind": "studio_image",
        "raw_content_retained": False,
        "owner_scoped": True,
    }


def list_assets(identity_id: object, *, limit: int = 100) -> dict[str, Any]:
    identity = _uuid(identity_id, "identity_id")
    safe_limit = max(1, min(int(limit or 100), 200))
    status = schema_status()
    if not status.get("schema_ready"):
        return {
            "component": "SMI Founder Library",
            "ready": False,
            "assets": (),
            "asset_count": 0,
            "raw_content_retained": False,
            "error": status.get("error"),
        }
    with postgres_db.connect(readonly=True) as connection:
        rows = connection.execute(
            """SELECT asset_id,conversation_id,request_id,source,asset_kind,
                      filename,mime_type,content_sha256,frame_count,created_at
               FROM smi_founder_assets
               WHERE identity_id=%s
               ORDER BY created_at DESC
               LIMIT %s""",
            (identity, safe_limit),
        ).fetchall()
    assets = tuple(
        {
            "asset_id": str(row[0]),
            "conversation_id": str(row[1]),
            "request_id": str(row[2]),
            "source": str(row[3]),
            "kind": str(row[4]),
            "filename": str(row[5]),
            "mime_type": str(row[6]),
            "sha256": str(row[7]),
            "frame_count": int(row[8]),
            "created_at": row[9].isoformat(),
            "raw_content_retained": False,
            "original_available": False,
            "studio_handoff_state": "fresh_upload_required",
            "studio_execution_granted": False,
        }
        for row in rows
    )
    return {
        "component": "SMI Founder Library",
        "ready": True,
        "assets": assets,
        "asset_count": len(assets),
        "raw_content_retained": False,
        "owner_scoped": True,
        "human_authority_final": True,
    }


def prepare_studio_handoff(
    connection: object, *, identity_id: object, asset_id: object
) -> dict[str, Any]:
    """Resolve an owner-scoped Saved Work asset without pretending to retain media.

    This index is metadata-only: an indexed asset is not a retrievable original.
    Never return another owner's metadata, source bytes, a download URL, or
    permission to generate, publish, distribute, or charge.
    """
    owner = _uuid(identity_id, "identity_id")
    asset = _uuid(asset_id, "asset_id")
    if not _table_available(connection):
        return {
            "asset_known": False,
            "original_available": False,
            "handoff_state": "index_unavailable",
            "studio_execution_granted": False,
            "publishing_granted": False,
            "distribution_granted": False,
        }
    row = connection.execute(
        """SELECT asset_id,source,asset_kind,filename,mime_type,raw_content_retained
           FROM smi_founder_assets WHERE identity_id=%s AND asset_id=%s""",
        (owner, asset),
    ).fetchone()
    if row is None:
        return {
            "asset_known": False,
            "original_available": False,
            "handoff_state": "not_found",
            "studio_execution_granted": False,
            "publishing_granted": False,
            "distribution_granted": False,
        }
    # This schema deliberately CHECKs raw_content_retained=FALSE. A future
    # separately authorised raw-media store must provide its own availability,
    # owner, consent, purpose, retention and revocation proofs before retrieval.
    return {
        "asset_known": True,
        "asset_id": str(row[0]),
        "source": str(row[1]),
        "kind": str(row[2]),
        "filename": str(row[3]),
        "mime_type": str(row[4]),
        "original_available": False,
        "handoff_state": "fresh_upload_required",
        "studio_execution_granted": False,
        "publishing_granted": False,
        "distribution_granted": False,
    }

# The original metadata schema and migration checksum remain unchanged.
# Vault storage is opt-in and uses a dedicated, operator-configured private root.
VAULT_MAX_BYTES = 20 * 1024 * 1024
VAULT_ACCESS_SECONDS = 30 * 24 * 60 * 60
_VAULT_IMAGE_MIMES = frozenset({"image/png", "image/jpeg", "image/webp"})
_VAULT_AUDIO_FORMATS = {
    "audio/wav": "wav", "audio/x-wav": "wav",
    "audio/mpeg": "mp3", "audio/mp3": "mp3",
}
_VAULT_MIMES = _VAULT_IMAGE_MIMES | frozenset(_VAULT_AUDIO_FORMATS) | {"video/mp4"}


def _validate_vault_media(raw: bytes, mime: str) -> None:
    """Decode a bounded original locally; never fetch external media."""
    if mime in _VAULT_IMAGE_MIMES:
        studio_media_backend._verified_image_metadata(base64.b64encode(raw).decode("ascii"), mime)
        return
    if mime == "video/mp4":
        studio_media_backend._verify_video_bytes(raw)
        return
    demuxer = _VAULT_AUDIO_FORMATS.get(mime)
    if demuxer is None:
        raise ValueError("founder_vault_asset_unsupported")
    binary = shutil.which("ffmpeg")
    if binary is None:
        raise RuntimeError("founder_vault_audio_decoder_unavailable")
    try:
        result = subprocess.run(
            [binary, "-nostdin", "-v", "error", "-xerror",
             "-protocol_whitelist", "pipe", "-f", demuxer, "-i", "pipe:0",
             "-map", "0:a:0", "-vn", "-sn", "-dn", "-t", "600",
             "-progress", "pipe:1", "-nostats", "-f", "null", "-"],
            input=raw, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=45, check=False,
        )
        times = [int(line.split(b"=", 1)[1]) for line in result.stdout.splitlines()
                 if line.startswith(b"out_time_us=") and line.split(b"=", 1)[1].isdigit()]
        if result.returncode or not times or not 0 < max(times) < 600_000_000:
            raise ValueError("founder_vault_audio_decode_failed")
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError("founder_vault_audio_decode_failed") from exc


def _vault_configuration() -> tuple[Path, Fernet]:
    root_value = os.environ.get("OAP_FOUNDER_MEDIA_VAULT_ROOT", "").strip()
    key = os.environ.get("OAP_FOUNDER_MEDIA_VAULT_KEY", "").strip()
    if not root_value or not key:
        raise RuntimeError("founder_vault_unconfigured")
    root = Path(root_value)
    try:
        if (not root.is_absolute() or root.resolve(strict=True) != root
                or not root.is_dir() or root.stat().st_mode & 0o077
                or root.stat().st_uid != os.getuid()):
            raise RuntimeError("founder_vault_root_unsafe")
        return root, Fernet(key.encode("ascii"))
    except (OSError, ValueError, UnicodeError) as exc:
        raise RuntimeError("founder_vault_configuration_invalid") from exc


def _vault_record(connection: object, identity_id: object, asset_id: object) -> tuple[str, str, str, str]:
    owner = _uuid(identity_id, "identity_id")
    asset = _uuid(asset_id, "asset_id")
    if not _table_available(connection):
        raise RuntimeError("founder_asset_schema_pending")
    row = connection.execute(
        """SELECT source,asset_kind,mime_type,content_sha256
           FROM smi_founder_assets WHERE identity_id=%s AND asset_id=%s""",
        (owner, asset),
    ).fetchone()
    if row is None:
        raise ValueError("founder_vault_asset_not_found")
    source, kind, mime, digest = map(str, row)
    supported = (
        (source == "studio_generation" and kind == "studio_image" and mime in _VAULT_IMAGE_MIMES)
        or (source == "chat_attachment" and kind == "audio" and mime in _VAULT_AUDIO_FORMATS)
        or (source in {"chat_attachment", "studio_generation"}
            and kind in {"video", "studio_video"} and mime == "video/mp4")
    )
    if not supported or not re.fullmatch(r"[a-f0-9]{64}", digest):
        raise ValueError("founder_vault_asset_unsupported")
    return owner, asset, mime, digest


@contextmanager
def _vault_mutation_lock(root: Path):
    """Serialize save, revoke and expiry cleanup without introducing a lock file."""
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    except OSError as exc:
        raise RuntimeError("founder_vault_busy_or_unavailable") from exc
    finally:
        os.close(fd)


def _vault_token(target: Path) -> bytes:
    try:
        fd = os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as handle:
            info = os.fstat(handle.fileno())
            limit = 2 * VAULT_MAX_BYTES + 1024
            if (not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077
                    or info.st_uid != os.getuid() or not 0 < info.st_size <= limit):
                raise RuntimeError("founder_vault_file_unsafe")
            token = handle.read(limit + 1)
            if len(token) > limit:
                raise RuntimeError("founder_vault_file_unsafe")
        return token
    except FileNotFoundError as exc:
        raise ValueError("founder_vault_original_not_found") from exc
    except OSError as exc:
        raise RuntimeError("founder_vault_read_failed") from exc


def _vault_read(root: Path, cipher: Fernet, owner: str, asset: str, digest: str) -> bytes:
    target = root / (owner + "_" + asset + ".vault")
    try:
        plaintext = cipher.decrypt(_vault_token(target), ttl=VAULT_ACCESS_SECONDS)
        binding = (owner + ":" + asset + ":").encode("ascii")
        if not plaintext.startswith(binding):
            raise RuntimeError("founder_vault_binding_invalid")
        raw = plaintext[len(binding):]
        if not 0 < len(raw) <= VAULT_MAX_BYTES or hashlib.sha256(raw).hexdigest() != digest:
            raise RuntimeError("founder_vault_integrity_failed")
        return raw
    except InvalidToken as exc:
        raise ValueError("founder_vault_expired_or_unavailable") from exc
    except OSError as exc:
        raise RuntimeError("founder_vault_read_failed") from exc


def save_private_original(connection: object, *, identity_id: object, asset_id: object,
                          raw: bytes, consent: bool) -> dict[str, Any]:
    """Retain only an exact, explicitly selected and validated original."""
    if consent is not True:
        raise ValueError("founder_vault_consent_required")
    owner, asset, mime, digest = _vault_record(connection, identity_id, asset_id)
    if not 0 < len(raw) <= VAULT_MAX_BYTES or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("founder_vault_original_mismatch")
    _validate_vault_media(raw, mime)
    root, cipher = _vault_configuration()
    target = root / (owner + "_" + asset + ".vault")
    token = cipher.encrypt((owner + ":" + asset + ":").encode("ascii") + raw)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=root, prefix=".vault-", delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(token)
            handle.flush()
            os.fsync(handle.fileno())
        # Never overwrite or extend consent silently. Roll back failed read-back.
        with _vault_mutation_lock(root):
            try:
                os.link(temporary, target)
            except FileExistsError as exc:
                raise ValueError("founder_vault_original_already_saved") from exc
            try:
                if _vault_read(root, cipher, owner, asset, digest) != raw:
                    raise RuntimeError("founder_vault_readback_failed")
            except (RuntimeError, ValueError):
                target.unlink(missing_ok=True)
                raise
    except OSError as exc:
        raise RuntimeError("founder_vault_save_failed") from exc
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return {"asset_id": asset, "saved": True, "sha256": digest,
            "access_seconds": VAULT_ACCESS_SECONDS, "encrypted_at_rest": True,
            "readback_verified": True, "published": False}


def read_private_original(connection: object, *, identity_id: object,
                          asset_id: object) -> tuple[bytes, str]:
    owner, asset, mime, digest = _vault_record(connection, identity_id, asset_id)
    root, cipher = _vault_configuration()
    return _vault_read(root, cipher, owner, asset, digest), mime


def delete_private_original(connection: object, *, identity_id: object,
                            asset_id: object) -> dict[str, Any]:
    owner, asset, _, _ = _vault_record(connection, identity_id, asset_id)
    root, _ = _vault_configuration()
    target = root / (owner + "_" + asset + ".vault")
    try:
        with _vault_mutation_lock(root):
            target.unlink(missing_ok=True)
    except OSError as exc:
        raise RuntimeError("founder_vault_delete_failed") from exc
    return {"asset_id": asset, "vault_copy_removed": True, "metadata_retained": True}

def index_private_media_import(connection: object, *, identity_id: object,
                               conversation_id: object, raw: bytes, mime: str) -> str:
    """Register an explicit audio/video original, not an old sampled-frame record."""
    owner = _uuid(identity_id, "identity_id")
    conversation = _uuid(conversation_id, "conversation_id")
    if not _table_available(connection):
        raise RuntimeError("founder_asset_schema_pending")
    if not connection.execute(
        "SELECT 1 FROM smi_conversations WHERE conversation_id=%s AND identity_id=%s",
        (conversation, owner),
    ).fetchone():
        raise ValueError("studio_conversation_not_owned")
    if mime not in _VAULT_AUDIO_FORMATS and mime != "video/mp4":
        raise ValueError("founder_vault_asset_unsupported")
    if not 0 < len(raw) <= VAULT_MAX_BYTES:
        raise ValueError("founder_vault_original_mismatch")
    _vault_configuration()
    request_id = str(uuid4())
    kind = "video" if mime == "video/mp4" else "audio"
    suffix = "mp4" if kind == "video" else _VAULT_AUDIO_FORMATS[mime]
    row = connection.execute(
        """INSERT INTO smi_founder_assets
           (identity_id,conversation_id,request_id,source,asset_kind,filename,
            mime_type,content_sha256,frame_count,raw_content_retained)
           VALUES (%s,%s,%s,'chat_attachment',%s,%s,%s,%s,0,FALSE)
           RETURNING asset_id""",
        (owner, conversation, request_id, kind, f"oap-original-{request_id[:8]}.{suffix}",
         mime, hashlib.sha256(raw).hexdigest()),
    ).fetchone()
    if not row:
        raise RuntimeError("founder_vault_index_failed")
    return str(row[0])


def cleanup_expired_originals(connection: object, *, identity_id: object,
                              asset_ids: object) -> dict[str, Any]:
    """Bounded, owner-scoped cleanup of authenticated expired vault objects only."""
    owner = _uuid(identity_id, "identity_id")
    if not isinstance(asset_ids, list) or len(asset_ids) > 100:
        raise ValueError("founder_vault_cleanup_scope_invalid")
    assets = tuple(dict.fromkeys(_uuid(item, "asset_id") for item in asset_ids))
    root, cipher = _vault_configuration()
    removed = 0
    skipped = 0
    now = int(time.time())
    with _vault_mutation_lock(root):
        for asset in assets:
            try:
                _, _, _, digest = _vault_record(connection, owner, asset)
                target = root / (owner + "_" + asset + ".vault")
                token = _vault_token(target)
                # extract_timestamp authenticates the token before expiry is trusted.
                timestamp = cipher.extract_timestamp(token)
                if now - timestamp <= VAULT_ACCESS_SECONDS:
                    continue
                raw = cipher.decrypt(token)
                binding = (owner + ":" + asset + ":").encode("ascii")
                if not raw.startswith(binding):
                    raise ValueError("founder_vault_binding_invalid")
                if hashlib.sha256(raw[len(binding):]).hexdigest() != digest:
                    raise ValueError("founder_vault_integrity_failed")
                target.unlink()
                removed += 1
            except (ValueError, InvalidToken, OSError, RuntimeError):
                skipped += 1
    return {"examined": len(assets), "expired_removed": removed,
            "skipped": skipped, "metadata_retained": True,
            "owner_scoped": True, "continuous_cleanup_proven": False}
