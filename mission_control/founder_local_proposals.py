"""Prepare exact first-party local code-change plans for Founder review."""
from __future__ import annotations

import hashlib
import re
from uuid import UUID, uuid4

from oap.contracts import ActionPlan, action_plan_digest

from .founder_local_write import _HASH, _PROTECTED, _SHA, _SOURCE, _TEST


def propose_local_file_write(
    *,
    path: object,
    revision: object,
    expected_sha256: object,
    content: object,
    tests: object,
    request_id: object = None,
) -> dict[str, object]:
    """Return a digest-bound plan only. No local or remote file is touched."""
    candidate = str(request_id or "").strip()
    request = str(UUID(candidate)) if candidate else str(uuid4())
    if not isinstance(path, str) or not _SOURCE.fullmatch(path) or path in _PROTECTED:
        raise PermissionError("local_source_path_protected")
    if not isinstance(revision, str) or not _SHA.fullmatch(revision):
        raise ValueError("invalid_exact_revision")
    if not isinstance(expected_sha256, str) or not _HASH.fullmatch(expected_sha256):
        raise ValueError("invalid_expected_source_hash")
    if not isinstance(content, str) or not 0 < len(content.encode("utf-8")) <= 65536:
        raise ValueError("bounded_content_required")
    if not isinstance(tests, list) or not 1 <= len(tests) <= 4 or any(
        not isinstance(item, str) or not _TEST.fullmatch(item) for item in tests
    ) or len(set(tests)) != len(tests):
        raise ValueError("bounded_test_selection_required")

    plan = ActionPlan(
        request_id=request,
        action_type="local.file.write",
        payload={
            "path": path,
            "revision": revision,
            "expected_sha256": expected_sha256,
            "content": content,
            "tests": tests,
        },
        requires_human_approval=True,
    )
    return {
        "request_id": request,
        "action_type": plan.action_type,
        "payload": plan.payload,
        "action_digest": action_plan_digest(plan),
        "proposed_content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
        "requires_human_approval": True,
        "next_gate": "Signed Human Authority approval and canonical Living Kernel",
        "execution_ready": False,
        "production_approved": False,
        "human_authority_final": True,
    }
