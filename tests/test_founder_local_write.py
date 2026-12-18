"""Signed local source repair: exact-digest, branch, rollback and Founder gates."""
from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pytest

from mission_control import founder_local_write
from mission_control.founder_local_proposals import propose_local_file_write
from oap.contracts import ActionPlan, BuilderContext, action_plan_digest
from oap.smi.sovereign_controls import SovereignControlPlane

REQUEST = str(uuid4())
RECEIPT = str(uuid4())
IDENTITY = str(uuid4())
FILE = "mission_control/example_repair.py"
TEST = "tests/test_example_repair.py"
OLD = "def target():\n    return 1\n"
NEW = "def target():\n    return 2\n"


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, check=True, text=True,
        capture_output=True, timeout=10,
    ).stdout.rstrip("\n")


@pytest.fixture
def local_repo(tmp_path, monkeypatch):
    root = tmp_path
    (root / "mission_control").mkdir()
    (root / "tests").mkdir()
    (root / FILE).write_text(OLD)
    (root / TEST).write_text("def test_ok():\n    assert True\n")
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.name", "SMI Test")
    _git(root, "config", "user.email", "local@example.test")
    _git(root, "add", "--", FILE, TEST)
    _git(root, "commit", "-qm", "initial")
    _git(root, "checkout", "-qb", "smi/repair")
    monkeypatch.setenv("OAP_LOCAL_MODE", "true")
    monkeypatch.delenv("OAP_SOVEREIGN_HALT", raising=False)
    monkeypatch.setattr(founder_local_write, "_root", lambda: root)
    return root


def _approved(root, *, content=NEW, expected_hash=None):
    revision = _git(root, "rev-parse", "HEAD")
    old_hash = expected_hash or hashlib.sha256(OLD.encode()).hexdigest()
    proposal = propose_local_file_write(
        path=FILE, content=content, revision=revision,
        expected_sha256=old_hash, tests=[TEST], request_id=REQUEST,
    )
    plan = ActionPlan(
        request_id=REQUEST, action_type="local.file.write",
        payload=proposal["payload"], requires_human_approval=True,
    )
    context = BuilderContext(
        request_id=REQUEST, receipt_id=RECEIPT, identity_id=IDENTITY,
        authority_level=0, action_digest=action_plan_digest(plan),
    )
    return proposal["payload"], context


def test_local_proposal_requires_exact_action_digest_and_keeps_execution_locked(local_repo):
    proposal = propose_local_file_write(
        path=FILE, content=NEW, revision=_git(local_repo, "rev-parse", "HEAD"),
        expected_sha256=hashlib.sha256(OLD.encode()).hexdigest(),
        tests=[TEST], request_id=REQUEST,
    )
    assert proposal["execution_ready"] is False
    assert proposal["requires_human_approval"] is True
    assert "local.file.write" in SovereignControlPlane().policy()["action_allowlist"]
    assert (local_repo / FILE).read_text() == OLD


def test_exact_digest_tampering_denied_before_any_write(local_repo):
    payload, context = _approved(local_repo)
    payload = {**payload, "content": "def target():\n    return 999\n"}
    with pytest.raises(founder_local_write.LocalWriteBlocked, match="digest"):
        founder_local_write.FounderLocalWriteAdapter().write_file(payload, context)
    assert (local_repo / FILE).read_text() == OLD


def test_exact_revision_source_hash_and_local_changes_fail_closed(local_repo):
    adapter = founder_local_write.FounderLocalWriteAdapter()
    payload, context = _approved(local_repo)
    mismatched = {**payload, "revision": "a" * 40}
    mismatched_context = BuilderContext(
        request_id=REQUEST, receipt_id=RECEIPT, identity_id=IDENTITY,
        authority_level=0, action_digest=action_plan_digest(ActionPlan(
            request_id=REQUEST, action_type="local.file.write", payload=mismatched,
            requires_human_approval=True,
        )),
    )
    with pytest.raises(founder_local_write.LocalWriteBlocked, match="revision"):
        adapter.write_file(mismatched, mismatched_context)

    wrong, wrong_context = _approved(local_repo, expected_hash="0" * 64)
    with pytest.raises(founder_local_write.LocalWriteBlocked, match="source_hash_changed"):
        adapter.write_file(wrong, wrong_context)

    (local_repo / FILE).write_text("local unique work")
    with pytest.raises(founder_local_write.LocalWriteBlocked, match="existing_local_changes"):
        adapter.write_file(payload, context)
    assert (local_repo / FILE).read_text() == "local unique work"


def test_main_branch_write_forbidden(local_repo):
    _git(local_repo, "checkout", "-q", "main")
    payload, context = _approved(local_repo)
    with pytest.raises(founder_local_write.LocalWriteBlocked, match="main_branch_write_forbidden"):
        founder_local_write.FounderLocalWriteAdapter().write_file(payload, context)


def test_changed_source_remains_uncommitted_and_backup_survives(local_repo, monkeypatch):
    payload, context = _approved(local_repo)
    monkeypatch.setattr(founder_local_write, "_test", lambda root, selected: None)
    founder_local_write.FounderLocalWriteAdapter().write_file(payload, context)
    assert (local_repo / FILE).read_text() == NEW
    assert (local_repo / ".git" / "oap-smi-rollback" / f"{RECEIPT}.bak").read_text() == OLD
    assert _git(local_repo, "status", "--porcelain") == f" M {FILE}"


def test_failed_tests_restore_original_and_preserve_backup(local_repo, monkeypatch):
    payload, context = _approved(local_repo)

    def rejected(root, selected):
        raise founder_local_write.LocalWriteBlocked("local_changed_function_tests_failed")

    monkeypatch.setattr(founder_local_write, "_test", rejected)
    with pytest.raises(founder_local_write.LocalWriteBlocked, match="tests_failed"):
        founder_local_write.FounderLocalWriteAdapter().write_file(payload, context)
    assert (local_repo / FILE).read_text() == OLD
    assert (local_repo / ".git" / "oap-smi-rollback" / f"{RECEIPT}.bak").read_text() == OLD
    assert _git(local_repo, "status", "--porcelain") == ""


def test_invalid_python_rejected_without_any_mutation(local_repo):
    payload, context = _approved(local_repo, content="def bad(:\n")
    with pytest.raises(founder_local_write.LocalWriteBlocked, match="syntax"):
        founder_local_write.FounderLocalWriteAdapter().write_file(payload, context)
    assert (local_repo / FILE).read_text() == OLD


def test_no_cloud_mode_or_protected_controls(local_repo):
    payload, context = _approved(local_repo)
    with patch.dict("os.environ", {"OAP_LOCAL_MODE": "false"}), pytest.raises(
        founder_local_write.LocalWriteBlocked, match="first_party"
    ):
        founder_local_write.FounderLocalWriteAdapter().write_file(payload, context)
    with pytest.raises(PermissionError, match="protected"):
        propose_local_file_write(
            path="mission_control/founder_kernel_execution.py",
            content=NEW,
            revision=_git(local_repo, "rev-parse", "HEAD"),
            expected_sha256=hashlib.sha256(OLD.encode()).hexdigest(),
            tests=[TEST],
        )
