"""Offline-first, fail-closed engineering acceptance for the existing SMI workspace.

This is a local, explicitly invoked test runner, NOT an autonomous writer.
It never grants Founder approval or bypasses Guardian/HRM/Living Kernel.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import subprocess
import sys
import time


class EngineeringGateError(PermissionError):
    """A mission did not satisfy its bounded offline acceptance contract."""


def run_local_acceptance(*, workspace: str, expected_revision: str,
                         tests: tuple[str, ...], timeout_seconds: int = 120) -> dict:
    """Execute only exact selected pytest files at the expected clean Git revision.

    The caller must separately obtain Founder approval for any source mutation.
    No shell, remote service, deployment, branch change, or GitHub token is used.
    """
    root = Path(workspace).resolve(strict=True)
    if not (root / ".git").exists():
        raise EngineeringGateError("not_canonical_git_workspace")
    if not isinstance(expected_revision, str) or len(expected_revision) != 40 or any(
        c not in "0123456789abcdef" for c in expected_revision
    ):
        raise EngineeringGateError("invalid_exact_revision")
    if not isinstance(tests, tuple) or not tests or len(tests) > 12:
        raise EngineeringGateError("invalid_test_scope")
    if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 300:
        raise EngineeringGateError("invalid_timeout")
    selected = []
    for name in tests:
        if not isinstance(name, str) or not name.startswith("tests/") or not name.endswith(".py"):
            raise EngineeringGateError("test_outside_allowlist")
        path = (root / name).resolve(strict=True)
        if not path.is_relative_to(root / "tests") or not path.is_file():
            raise EngineeringGateError("test_path_escape")
        selected.append(str(path))
    def git(*args: str) -> str:
        result = subprocess.run(
            ["git", *args], cwd=root, capture_output=True, text=True,
            timeout=10, check=True,
        )
        return result.stdout.strip()
    if git("rev-parse", "HEAD") != expected_revision:
        raise EngineeringGateError("revision_mismatch")
    if git("status", "--porcelain", "--untracked-files=normal"):
        raise EngineeringGateError("workspace_not_clean")
    started = time.monotonic()
    env = {key: value for key, value in os.environ.items()
           if key not in ("OAP_GITHUB_TOKEN", "OAP_SMI_GITHUB_READ_TOKEN",
                          "GITHUB_TOKEN", "GH_TOKEN", "OPENAI_API_KEY")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    try:
        result = subprocess.run(
            [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", *selected],
            cwd=root, env=env, capture_output=True, text=True,
            timeout=timeout_seconds, check=False,
        )
        outcome = "passed" if result.returncode == 0 else "failed"
    except subprocess.TimeoutExpired:
        outcome = "timeout"
    # Tests may mutate the workspace. Such a result cannot be certified.
    if git("rev-parse", "HEAD") != expected_revision or git("status", "--porcelain", "--untracked-files=normal"):
        raise EngineeringGateError("workspace_changed_during_acceptance")
    return {
        "status": outcome,
        "revision": expected_revision,
        "test_count": len(selected),
        "duration_seconds": round(time.monotonic() - started, 3),
        "commander_independently_verified": False,
        "guardian_hrm_approved": False,
        "engineering_execution_verified": False,
        "source_modified": False,
        "production_approved": False,
        "human_authority_final": True,
    }
