from __future__ import annotations

from pathlib import Path

import pytest

from mission_control import smi_founder_assets

ROOT = Path(__file__).resolve().parents[1]


class FakeConnection:
    def __init__(self, *, table_ready: bool = True):
        self.table_ready = table_ready
        self.inserts = []

    def execute(self, sql, params=()):
        if "information_schema.tables" in sql:
            return FakeResult((1,) if self.table_ready else None)
        if "INSERT INTO smi_founder_assets" in sql:
            self.inserts.append((sql, params))
            return FakeResult((f"00000000-0000-0000-0000-{len(self.inserts):012d}",))
        raise AssertionError(f"Unexpected SQL: {sql}")


class FakeResult:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


def test_founder_asset_schema_is_metadata_only_and_owner_scoped():
    schema = "\n".join(smi_founder_assets.ASSET_SCHEMA_STATEMENTS)

    assert "identity_id UUID NOT NULL REFERENCES oap_identities" in schema
    assert "conversation_id UUID NOT NULL REFERENCES smi_conversations" in schema
    assert "content_sha256 TEXT NOT NULL" in schema
    assert "raw_content_retained BOOLEAN NOT NULL DEFAULT FALSE" in schema
    assert "CHECK (raw_content_retained=FALSE)" in schema
    assert "BYTEA" not in schema
    assert "image_bytes" not in schema


def test_founder_asset_migration_requires_explicit_human_approval():
    with pytest.raises(RuntimeError, match="Explicit human approval"):
        smi_founder_assets.init_schema()

    dry = smi_founder_assets.init_schema(assume_yes=True, dry_run=True)
    assert dry["dry_run"] is True
    assert dry["migration"] == smi_founder_assets.ASSET_MIGRATION_VERSION
    assert dry["raw_content_retained"] is False


def test_chat_asset_index_fails_open_for_chat_but_truthfully_reports_pending_schema():
    connection = FakeConnection(table_ready=False)

    result = smi_founder_assets.record_chat_assets(
        connection,
        identity_id="00000000-0000-0000-0000-000000000001",
        conversation_id="00000000-0000-0000-0000-000000000002",
        request_id="00000000-0000-0000-0000-000000000003",
        media={
            "kind": "document",
            "filename": "plan.pdf",
            "mime": "application/pdf",
            "sha256": "a" * 64,
            "frame_count": 0,
        },
    )

    assert result == {
        "indexed": False,
        "asset_count": 0,
        "reason": "founder_asset_schema_pending",
        "raw_content_retained": False,
    }
    assert connection.inserts == []


def test_chat_asset_index_records_only_secret_safe_metadata():
    connection = FakeConnection(table_ready=True)

    result = smi_founder_assets.record_chat_assets(
        connection,
        identity_id="00000000-0000-0000-0000-000000000001",
        conversation_id="00000000-0000-0000-0000-000000000002",
        request_id="00000000-0000-0000-0000-000000000003",
        image_data="data:image/png;base64,ZmFrZQ==",
        media={
            "kind": "document",
            "filename": "plan.pdf",
            "mime": "application/pdf",
            "sha256": "b" * 64,
            "frame_count": 0,
        },
    )

    assert result["indexed"] is True
    assert result["asset_count"] == 2
    assert result["raw_content_retained"] is False
    assert len(connection.inserts) == 2
    serialized = repr(connection.inserts)
    assert "ZmFrZQ==" not in serialized
    assert "raw_content_retained" in serialized


def test_master_workspace_exposes_founder_library_without_false_green():
    base = (ROOT / "mission_control" / "templates" / "ollama_chat_base.html").read_text()
    wrapper = (ROOT / "mission_control" / "templates" / "ollama_chat.html").read_text()
    final = (ROOT / "mission_control" / "static" / "smi_chat_final.js").read_text()

    assert 'data-oap-action="founder-library"' in base
    assert "Founder Library" in base
    assert "founderLibraryUrl" in wrapper
    assert "cfg.founderLibraryUrl" in final
    assert "d?.ready===false" in final
    assert "d?.green===false" in final
    assert "d?.schema_ready===false" in final
    assert "founderLibrary:true" in final


def test_chat_runtime_indexes_assets_inside_governed_transaction():
    runtime = (ROOT / "mission_control" / "smi_chat_runtime_core.py").read_text()

    assert "smi_founder_assets.record_chat_assets(" in runtime
    assert '"founder_assets": founder_assets' in runtime
    assert '"founder_assets_indexed"' in runtime
    assert '"raw_media_retained": False' in runtime


def test_founder_asset_boot_migration_is_explicitly_opt_in():
    init_source = (ROOT / "mission_control" / "__init__.py").read_text()

    assert 'OAP_FOUNDER_ASSETS_MIGRATION_ON_BOOT' in init_source
    assert 'smi_founder_assets.init_schema(assume_yes=True)' in init_source
    assert '"event": "oap_founder_assets_migration"' in init_source


OWNER = "11111111-1111-4111-8111-111111111111"
OTHER = "22222222-2222-4222-8222-222222222222"
ASSET = "33333333-3333-4333-8333-333333333333"


class Result:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class Store:
    def __init__(self, *, table=True, owner=OWNER):
        self.table = table
        self.owner = owner
        self.queries = []

    def execute(self, sql, params=()):
        self.queries.append((sql, params))
        if "information_schema.tables" in sql:
            return Result((1,) if self.table else None)
        if "FROM smi_founder_assets WHERE identity_id=%s AND asset_id=%s" in sql:
            if params != (self.owner, ASSET):
                return Result(None)
            return Result((ASSET, "chat_image", "image", "approved.png", "image/png", False))
        raise AssertionError(f"Unexpected SQL: {sql}")


def test_known_asset_requires_fresh_upload_not_false_reuse():
    store = Store()
    result = smi_founder_assets.prepare_studio_handoff(
        store, identity_id=OWNER, asset_id=ASSET
    )
    assert result["asset_known"] is True
    assert result["original_available"] is False
    assert result["handoff_state"] == "fresh_upload_required"
    assert result["studio_execution_granted"] is False
    assert result["publishing_granted"] is False
    assert result["distribution_granted"] is False
    assert "bytes" not in result and "download_url" not in result
    assert store.queries[-1][1] == (OWNER, ASSET)


def test_other_owner_cannot_discover_asset_metadata():
    result = smi_founder_assets.prepare_studio_handoff(
        Store(owner=OWNER), identity_id=OTHER, asset_id=ASSET
    )
    assert result["asset_known"] is False
    assert result["handoff_state"] == "not_found"
    assert "filename" not in result


def test_missing_asset_fails_closed():
    result = smi_founder_assets.prepare_studio_handoff(
        Store(owner=OTHER), identity_id=OWNER, asset_id=ASSET
    )
    assert result["original_available"] is False
    assert result["handoff_state"] == "not_found"


def test_missing_optional_index_does_not_claim_media_reuse():
    store = Store(table=False)
    result = smi_founder_assets.prepare_studio_handoff(
        store, identity_id=OWNER, asset_id=ASSET
    )
    assert result["handoff_state"] == "index_unavailable"
    assert result["original_available"] is False
    assert len(store.queries) == 1


def test_founder_library_lists_metadata_as_not_reusable(monkeypatch):
    from contextlib import nullcontext
    from datetime import UTC, datetime

    class LibraryStore:
        def execute(self, sql, params=()):
            if "FROM smi_founder_assets" in sql:
                class Rows:
                    def fetchall(self):
                        return [(
                            ASSET, "44444444-4444-4444-8444-444444444444",
                            "55555555-5555-4555-8555-555555555555",
                            "chat_image", "image", "approved.png", "image/png",
                            "a" * 64, 0, datetime(2026, 9, 21, tzinfo=UTC),
                        )]
                return Rows()
            raise AssertionError(f"Unexpected SQL: {sql}")

    monkeypatch.setattr(
        smi_founder_assets, "schema_status", lambda: {"schema_ready": True}
    )
    monkeypatch.setattr(
        smi_founder_assets.postgres_db,
        "connect",
        lambda readonly=False: nullcontext(LibraryStore()),
    )

    result = smi_founder_assets.list_assets(OWNER)
    assert result["asset_count"] == 1
    asset = result["assets"][0]
    assert asset["original_available"] is False
    assert asset["studio_handoff_state"] == "fresh_upload_required"
    assert asset["studio_execution_granted"] is False
    assert asset["raw_content_retained"] is False


def test_recovered_library_handoff_uses_existing_file_picker():
    source = (ROOT / "mission_control/static/smi_chat_final.js").read_text()
    assert 'actionId==="founder-library"' in source
    assert "Fresh upload required" in source
    assert "Re-upload for Studio" in source
    assert 'picker.click()' in source
    assert '"#image-input"' in source
    assert '"#media-input"' in source

def test_private_vault_requires_consent_and_exact_owner_original(tmp_path, monkeypatch):
    import hashlib
    import io

    from cryptography.fernet import Fernet
    from PIL import Image

    class VaultStore:
        def execute(self, sql, params=()):
            if "information_schema.tables" in sql:
                return FakeResult((1,))
            assert "WHERE identity_id=%s AND asset_id=%s" in sql
            if params == (OWNER, ASSET):
                return FakeResult(("studio_generation", "studio_image", "image/png", digest))
            return FakeResult(None)

    buffer = io.BytesIO()
    Image.new("RGB", (16, 12), "red").save(buffer, format="PNG")
    raw = buffer.getvalue()
    digest = hashlib.sha256(raw).hexdigest()
    root = tmp_path / "vault"
    root.mkdir(mode=0o700)
    monkeypatch.setenv("OAP_FOUNDER_MEDIA_VAULT_ROOT", str(root))
    monkeypatch.setenv("OAP_FOUNDER_MEDIA_VAULT_KEY", Fernet.generate_key().decode("ascii"))
    store = VaultStore()

    with pytest.raises(ValueError, match="consent_required"):
        smi_founder_assets.save_private_original(
            store, identity_id=OWNER, asset_id=ASSET, raw=raw, consent=False,
        )
    with pytest.raises(ValueError, match="original_mismatch"):
        smi_founder_assets.save_private_original(
            store, identity_id=OWNER, asset_id=ASSET, raw=b"wrong", consent=True,
        )
    saved = smi_founder_assets.save_private_original(
        store, identity_id=OWNER, asset_id=ASSET, raw=raw, consent=True,
    )
    assert saved["readback_verified"] is True
    assert saved["encrypted_at_rest"] is True
    assert raw not in next(root.glob("*.vault")).read_bytes()
    assert smi_founder_assets.read_private_original(
        store, identity_id=OWNER, asset_id=ASSET,
    ) == (raw, "image/png")
    with pytest.raises(ValueError, match="asset_not_found"):
        smi_founder_assets.read_private_original(store, identity_id=OTHER, asset_id=ASSET)
    with pytest.raises(ValueError, match="already_saved"):
        smi_founder_assets.save_private_original(
            store, identity_id=OWNER, asset_id=ASSET, raw=raw, consent=True,
        )
    assert smi_founder_assets.delete_private_original(
        store, identity_id=OWNER, asset_id=ASSET,
    )["vault_copy_removed"] is True
    with pytest.raises(ValueError, match="original_not_found"):
        smi_founder_assets.read_private_original(store, identity_id=OWNER, asset_id=ASSET)

@pytest.mark.parametrize("mime", ["audio/wav", "video/mp4"])
def test_private_media_import_indexes_exact_original_and_reads_back(tmp_path, monkeypatch, mime):
    import hashlib
    import shutil
    import subprocess

    from cryptography.fernet import Fernet

    if not shutil.which("ffmpeg"):
        pytest.skip("Local media decoder unavailable")
    original = tmp_path / ("original.wav" if mime == "audio/wav" else "original.mp4")
    source = ["-f", "lavfi", "-i", "sine=frequency=440:duration=1"] if mime == "audio/wav" else [
        "-f", "lavfi", "-i", "color=c=red:s=160x90:r=24:d=1",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
    ]
    subprocess.run(["ffmpeg", "-v", "error", *source, str(original)],
                   check=True, capture_output=True, timeout=30)
    raw = original.read_bytes()
    root = tmp_path / "vault"
    root.mkdir(mode=0o700)
    monkeypatch.setenv("OAP_FOUNDER_MEDIA_VAULT_ROOT", str(root))
    monkeypatch.setenv("OAP_FOUNDER_MEDIA_VAULT_KEY", Fernet.generate_key().decode("ascii"))
    conversation = "44444444-4444-4444-8444-444444444444"

    class ImportedStore:
        record = None

        def execute(self, sql, params=()):
            if "information_schema.tables" in sql:
                return FakeResult((1,))
            if "FROM smi_conversations" in sql:
                return FakeResult((1,) if params == (conversation, OWNER) else None)
            if "INSERT INTO smi_founder_assets" in sql:
                assert params[0:2] == (OWNER, conversation)
                assert params[-1] == hashlib.sha256(raw).hexdigest()
                self.record = ("chat_attachment", params[3], params[5], params[6])
                return FakeResult((ASSET,))
            if "FROM smi_founder_assets WHERE identity_id=%s AND asset_id=%s" in sql:
                return FakeResult(self.record if params == (OWNER, ASSET) else None)
            raise AssertionError(sql)

    store = ImportedStore()
    with pytest.raises(ValueError, match="conversation_not_owned"):
        smi_founder_assets.index_private_media_import(
            store, identity_id=OTHER, conversation_id=conversation, raw=raw, mime=mime,
        )
    asset = smi_founder_assets.index_private_media_import(
        store, identity_id=OWNER, conversation_id=conversation, raw=raw, mime=mime,
    )
    assert asset == ASSET
    saved = smi_founder_assets.save_private_original(
        store, identity_id=OWNER, asset_id=asset, raw=raw, consent=True,
    )
    assert saved["readback_verified"] is True
    assert smi_founder_assets.read_private_original(
        store, identity_id=OWNER, asset_id=asset,
    ) == (raw, mime)
    store.record = ("chat_attachment", "video", "video/sampled-frames", "a" * 64)
    with pytest.raises(ValueError, match="asset_unsupported"):
        smi_founder_assets.read_private_original(store, identity_id=OWNER, asset_id=asset)


def test_private_audio_rejects_invalid_content():
    import shutil

    if not shutil.which("ffmpeg"):
        pytest.skip("Local audio decoder unavailable")
    with pytest.raises(ValueError, match="audio_decode_failed"):
        smi_founder_assets._validate_vault_media(b"not a wave file", "audio/wav")

def test_private_expiry_cleanup_only_removes_authenticated_expired_owner_copy(tmp_path, monkeypatch):
    import hashlib
    import time

    from cryptography.fernet import Fernet

    root = tmp_path / "vault"
    root.mkdir(mode=0o700)
    cipher = Fernet(Fernet.generate_key())
    monkeypatch.setattr(smi_founder_assets, "_vault_configuration", lambda: (root, cipher))
    now = int(time.time())
    raw = b"exact original bytes"
    digest = hashlib.sha256(raw).hexdigest()
    fresh = "66666666-6666-4666-8666-666666666666"
    corrupt = "77777777-7777-4777-8777-777777777777"
    wrong_binding = "88888888-8888-4888-8888-888888888888"
    old = now - smi_founder_assets.VAULT_ACCESS_SECONDS - 60

    def write(owner, asset, token):
        target = root / (owner + "_" + asset + ".vault")
        target.write_bytes(token)
        target.chmod(0o600)
        return target

    def token(owner, asset, timestamp):
        return cipher.encrypt_at_time((owner + ":" + asset + ":").encode("ascii") + raw, timestamp)

    expired = write(OWNER, ASSET, token(OWNER, ASSET, old))
    recent = write(OWNER, fresh, token(OWNER, fresh, now))
    damaged = write(OWNER, corrupt, b"not authenticated")
    swapped = write(OWNER, wrong_binding, token(OTHER, wrong_binding, old))
    other = write(OTHER, ASSET, token(OTHER, ASSET, old))

    class CleanupStore:
        def execute(self, sql, params=()):
            if "information_schema.tables" in sql:
                return FakeResult((1,))
            assert "WHERE identity_id=%s AND asset_id=%s" in sql
            if params[0] == OWNER:
                return FakeResult(("studio_generation", "studio_image", "image/png", digest))
            return FakeResult(None)

    result = smi_founder_assets.cleanup_expired_originals(
        CleanupStore(), identity_id=OWNER, asset_ids=[ASSET, fresh, corrupt, wrong_binding],
    )
    assert result["expired_removed"] == 1
    assert result["skipped"] == 2
    assert not expired.exists()
    assert all(path.exists() for path in (recent, damaged, swapped, other))
    assert result["metadata_retained"] is True
    assert result["continuous_cleanup_proven"] is False
    with pytest.raises(ValueError, match="cleanup_scope_invalid"):
        smi_founder_assets.cleanup_expired_originals(
            CleanupStore(), identity_id=OWNER, asset_ids=[ASSET] * 101,
        )

