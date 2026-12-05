"""Signed Founder-only, offline local source writes with exact-revision rollback.

The existing Living Kernel supplies BuilderContext after a valid, single-use
approval. This adapter cannot mint receipts, approve itself, deploy or merge.
"""
from __future__ import annotations

import ast
import hashlib
import hmac
import os
import re
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import UUID

from oap.contracts import ActionPlan, BuilderContext, action_plan_digest

_SHA = re.compile(r"^[0-9a-f]{40}$")
_HASH = re.compile(r"^[0-9a-f]{64}$")
_SOURCE = re.compile(r"^(?:mission_control/[a-z0-9_]+|tests/test_[a-z0-9_]+)\.py$")
_TEST = re.compile(r"^tests/test_[a-z0-9_]+\.py$")
_PROTECTED = frozenset({
    "mission_control/approval_service.py",
    "mission_control/authority.py",
    "mission_control/autonomy_levels.py",
    "mission_control/engineering_dispatch.py",
    "mission_control/founder_action_approval.py",
    "mission_control/founder_kernel_execution.py",
    "mission_control/founder_local_write.py",
    "mission_control/organism_runtime.py",
    "mission_control/organism_worker.py",
    "mission_control/postgres_db.py",
    "mission_control/web_security.py",
})


class LocalWriteBlocked(PermissionError):
    """No unsafe or unapproved local mutation may proceed."""


def _root() -> Path:
    return Path(__file__).resolve().parents[1]


def _git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=root, check=True,
        capture_output=True, text=True, timeout=10,
    )
    # Git porcelain uses a meaningful leading status column; preserve it.
    return result.stdout.rstrip("\n")


def _regular_tracked(root: Path, relative: str) -> Path:
    target = root / relative
    if target.is_symlink() or target.parent.is_symlink():
        raise LocalWriteBlocked("symlink_source_forbidden")
    if not target.is_file() or not target.resolve().is_relative_to(root):
        raise LocalWriteBlocked("source_outside_canonical_workspace")
    if not stat.S_ISREG(target.stat().st_mode):
        raise LocalWriteBlocked("source_not_regular")
    _git(root, "ls-files", "--error-unmatch", "--", relative)
    return target


def _atomic_replace(target: Path, data: bytes, mode: int) -> None:
    fd, name = tempfile.mkstemp(prefix=".oap-smi-", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            os.fchmod(handle.fileno(), mode)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(name, target)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def _test(root: Path, selected: tuple[str, ...]) -> None:
    env = {
        key: os.environ[key]
        for key in ("PATH", "HOME", "TMPDIR", "LANG", "LC_ALL", "TERM")
        if key in os.environ
    }
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    result = subprocess.run(
        [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", *selected],
        cwd=root, capture_output=True, text=True, env=env,
        timeout=90, check=False,
    )
    if result.returncode != 0:
        raise LocalWriteBlocked("local_changed_function_tests_failed")


class FounderLocalWriteAdapter:
    """Exact one-file change with a durable local rollback copy."""

    def write_file(self, payload: dict, context: BuilderContext) -> None:
        if not isinstance(context, BuilderContext):
            raise LocalWriteBlocked("verified_builder_context_required")
        if context.authority_level != 0 or not context.receipt_id or not context.action_digest:
            raise LocalWriteBlocked("signed_founder_context_required")
        expected_digest = action_plan_digest(ActionPlan(
            request_id=context.request_id,
            action_type="local.file.write",
            payload=payload,
            requires_human_approval=True,
        ))
        if not hmac.compare_digest(expected_digest, context.action_digest):
            raise LocalWriteBlocked("exact_signed_action_digest_mismatch")
        if os.getenv("OAP_LOCAL_MODE", "").strip().lower() not in {"1", "true", "yes"}:
            raise LocalWriteBlocked("first_party_local_mode_required")
        if os.getenv("OAP_SOVEREIGN_HALT", "").strip().lower() in {"1", "true", "yes", "on"}:
            raise LocalWriteBlocked("sovereign_halt_active")

        path = payload.get("path")
        revision = payload.get("revision")
        expected_hash = payload.get("expected_sha256")
        content = payload.get("content")
        tests = payload.get("tests")
        if not isinstance(path, str) or not _SOURCE.fullmatch(path) or path in _PROTECTED:
            raise LocalWriteBlocked("protected_or_unapproved_source_path")
        if not isinstance(revision, str) or not _SHA.fullmatch(revision):
            raise LocalWriteBlocked("invalid_exact_revision")
        if not isinstance(expected_hash, str) or not _HASH.fullmatch(expected_hash):
            raise LocalWriteBlocked("invalid_expected_source_hash")
        if not isinstance(content, str) or not 0 < len(content.encode("utf-8")) <= 65536:
            raise LocalWriteBlocked("invalid_bounded_source_content")
        if not isinstance(tests, list) or not 1 <= len(tests) <= 4:
            raise LocalWriteBlocked("bounded_tests_required")
        if any(not isinstance(t, str) or not _TEST.fullmatch(t) for t in tests):
            raise LocalWriteBlocked("unapproved_test_selection")
        if len(set(tests)) != len(tests):
            raise LocalWriteBlocked("duplicate_test_selection")
        try:
            UUID(context.receipt_id)
        except (TypeError, ValueError) as exc:
            raise LocalWriteBlocked("invalid_founder_receipt") from exc

        root = _root()
        if not (root / ".git").is_dir() or _git(root, "rev-parse", "--show-toplevel") != str(root):
            raise LocalWriteBlocked("canonical_repository_not_verified")
        if _git(root, "rev-parse", "HEAD") != revision:
            raise LocalWriteBlocked("revision_mismatch_preserve_local_work")
        active_branch = _git(root, "branch", "--show-current")
        if not active_branch or active_branch in {"main", "master"}:
            raise LocalWriteBlocked("main_branch_write_forbidden")
        if _git(root, "status", "--porcelain", "--untracked-files=normal"):
            raise LocalWriteBlocked("existing_local_changes_preserved")
        target = _regular_tracked(root, path)
        for test in tests:
            _regular_tracked(root, test)

        original = target.read_bytes()
        if hashlib.sha256(original).hexdigest() != expected_hash:
            raise LocalWriteBlocked("source_hash_changed")
        new_bytes = content.encode("utf-8")
        if new_bytes == original:
            raise LocalWriteBlocked("no_material_source_change")
        try:
            ast.parse(content, filename=path)
        except SyntaxError as exc:
            raise LocalWriteBlocked("candidate_python_syntax_invalid") from exc
        mode = stat.S_IMODE(target.stat().st_mode)

        backup_directory = root / ".git" / "oap-smi-rollback"
        backup_directory.mkdir(mode=0o700, exist_ok=True)
        if backup_directory.is_symlink():
            raise LocalWriteBlocked("rollback_directory_invalid")
        backup = backup_directory / f"{context.receipt_id}.bak"
        fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(original)
            handle.flush()
            os.fsync(handle.fileno())

        changed = False
        try:
            _atomic_replace(target, new_bytes, mode)
            changed = True
            _test(root, tuple(tests))
            if _git(root, "rev-parse", "HEAD") != revision:
                raise LocalWriteBlocked("revision_changed_during_tests")
            if _git(root, "status", "--porcelain", "--untracked-files=normal") != f" M {path}":
                raise LocalWriteBlocked("unexpected_workspace_changes_during_tests")
        except BaseException:
            # Never overwrite a concurrent edit. The immutable backup remains
            # available for Founder/Commander-assisted recovery.
            if changed and target.is_file() and target.read_bytes() == new_bytes:
                _atomic_replace(target, original, mode)
            raise
        # Deliberately keep the candidate uncommitted and rollback file durable.
        # Commander must independently inspect the resulting diff and receipts.


def register_local_builder_actions(builders) -> None:
    builders.register("local.file.write", FounderLocalWriteAdapter().write_file)
