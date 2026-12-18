"""Bounded engineering dispatch for the canonical SMI Organiser.

One mission runs an offline test gate, or one existing signed Living Kernel action.
No scheduler, new authority, hidden network calls or autonomous permission escalation.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from . import founder_kernel_execution
from .offline_engineering_acceptance import run_local_acceptance

OFFLINE_TEST_SCOPE = (
    "tests/test_engineering_dispatch.py",
    "tests/test_offline_engineering_acceptance.py",
)


@dataclass(frozen=True)
class EngineeringMission:
    mission_id: str
    mode: str
    workspace: str = ""
    revision: str = ""
    tests: tuple[str, ...] = ()
    identity_id: str = ""
    receipt_id: str = ""
    action_plan: dict[str, Any] | None = None


def dispatch(mission: EngineeringMission, *, commander_reviewed: bool = False,
             guardian_passed: bool = False, hrm_ready: bool = False) -> dict[str, Any]:
    """Dispatch one pre-scoped action through existing governed capabilities.

    Offline acceptance is non-consequential. Source mutation is only possible via
    the pre-existing exact-digest signed Founder Living Kernel bridge.
    Commander review is required for release, not invented by this dispatcher.
    """
    if not isinstance(mission, EngineeringMission):
        raise TypeError("canonical_engineering_mission_required")
    if not isinstance(mission.mission_id, str) or not 1 <= len(mission.mission_id) <= 120:
        raise ValueError("invalid_mission_id")
    if mission.mode == "offline_acceptance":
        if mission.action_plan is not None or mission.receipt_id or mission.identity_id:
            raise PermissionError("mixed_mission_authority_forbidden")
        result = run_local_acceptance(
            workspace=mission.workspace,
            expected_revision=mission.revision,
            tests=mission.tests,
        )
        return {
            "mission_id": mission.mission_id,
            "dispatch_mode": mission.mode,
            "execution": result,
            "commander_reviewed": False,
            "guardian_passed": False,
            "hrm_ready": False,
            "release_approved": False,
            "human_authority_final": True,
        }
    if mission.mode == "founder_approved_action":
        if mission.tests or mission.workspace or mission.revision:
            raise PermissionError("mixed_mission_authority_forbidden")
        if guardian_passed is not True or hrm_ready is not True:
            raise PermissionError("guardian_hrm_gate_required")
        if not mission.identity_id or not mission.receipt_id or not isinstance(mission.action_plan, dict):
            raise PermissionError("signed_founder_action_required")
        # This existing bridge checks human identity, receipt signature, exact
        # ActionPlan digest, sovereign policy and replay prevention itself.
        result = founder_kernel_execution.execute_approved_action(
            identity_id=mission.identity_id,
            receipt_id=mission.receipt_id,
            plan_payload=mission.action_plan,
        )
        return {
            "mission_id": mission.mission_id,
            "dispatch_mode": mission.mode,
            "execution": result,
            "commander_reviewed": False,
            "guardian_passed": guardian_passed,
            "hrm_ready": hrm_ready,
            "release_approved": False,
            "human_authority_final": True,
        }
    raise ValueError("unsupported_engineering_dispatch_mode")


def offline_acceptance_capability() -> dict[str, object]:
    """Truthful request-button boundary, not native worker health evidence.

    A first-party VPS container without a clean local checkout is deliberately
    not an authorized host for arbitrary test execution.
    """
    import os
    from pathlib import Path

    local_mode = os.environ.get("OAP_LOCAL_MODE", "").strip().lower() in {
        "true", "1", "yes",
    }
    canonical_checkout = (Path(__file__).resolve().parents[1] / ".git").is_dir()
    if not local_mode:
        reason = "Local-only tests are locked on this server; no approved checkout or worker execution is implied."
    elif not canonical_checkout:
        reason = "Canonical local Git checkout is unavailable; tests remain locked."
    else:
        reason = "Local request permitted; actual worker and PostgreSQL execution still require receipts."
    return {
        "request_allowed": bool(local_mode and canonical_checkout),
        "reason": reason,
        "worker_verified": False,
        "human_authority_final": True,
    }


def queue_offline_acceptance(*, identity_id: str, test_spec: str) -> str:
    """Queue one explicitly Founder-requested, non-writing native test job.

    This uses the existing PostgreSQL queue and audit receipts. It cannot
    execute arbitrary shell commands, select a workspace or grant approvals.
    """
    import hashlib
    import os
    import re
    import subprocess
    from pathlib import Path
    from uuid import UUID

    from .organism_runtime import PostgresRuntimeStore

    if os.environ.get("OAP_LOCAL_MODE", "").strip().lower() not in {"true", "1", "yes"}:
        raise PermissionError("first_party_local_mode_required")
    identity = str(UUID(str(identity_id)))
    if not isinstance(test_spec, str):
        raise TypeError("invalid_test_selection")
    tests = tuple(line.strip() for line in test_spec.splitlines() if line.strip())
    if not 1 <= len(tests) <= 6 or len(set(tests)) != len(tests):
        raise ValueError("invalid_bounded_test_selection")
    if tests != OFFLINE_TEST_SCOPE:
        raise PermissionError("engineering_scope_not_preapproved")
    root = Path(__file__).resolve().parents[1]
    if not (root / ".git").is_dir():
        raise PermissionError("canonical_repository_not_available")
    for name in tests:
        if not re.fullmatch(r"tests/test_[a-z0-9_]{1,90}\.py", name):
            raise ValueError("test_not_allowlisted")
        selected = (root / name).resolve(strict=True)
        if not selected.is_file() or not selected.is_relative_to(root / "tests"):
            raise PermissionError("test_outside_canonical_workspace")

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=root, capture_output=True, text=True,
            timeout=10, check=True,
        ).stdout.strip()

    revision = git("rev-parse", "HEAD")
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise PermissionError("exact_revision_unavailable")
    if git("status", "--porcelain", "--untracked-files=normal"):
        raise PermissionError("local_work_present_no_overwrite")
    digest = hashlib.sha256("\n".join(tests).encode("utf-8")).hexdigest()
    key = f"smi-offline-acceptance:{identity}:{revision}:{digest}"
    return PostgresRuntimeStore().enqueue(
        "ENGINEERING_ACCEPTANCE",
        {"source": "organiser", "identity_id": identity,
         "revision": revision, "tests": list(tests)},
        idempotency_key=key,
        max_attempts=1, priority=80,
    )



def latest_offline_acceptance_status(*, identity_id: str) -> dict[str, object]:
    """Read the Founder's latest existing job, not an invented live status.

    No new queue, job, worker or write is created by this lookup.
    """
    from uuid import UUID

    from . import postgres_db

    identity = str(UUID(str(identity_id)))
    with postgres_db.connect(readonly=True) as connection:
        row = connection.execute(
            """SELECT job_id FROM oap_runtime_jobs
               WHERE job_type='ENGINEERING_ACCEPTANCE'
                 AND payload->>'identity_id'=%s
               ORDER BY created_at DESC, job_id DESC LIMIT 1""",
            (identity,),
        ).fetchone()
    if row is None:
        return {
            "queue_state": "Unknown",
            "test_status": "Unknown",
            "independent_verification": False,
        }
    return offline_acceptance_status(identity_id=identity, job_id=str(row[0]))


def offline_acceptance_status(*, identity_id: str, job_id: str) -> dict[str, object]:
    """Owner-scoped read of durable native receipts; unknown is never Green."""
    import json
    from uuid import UUID

    from . import postgres_db

    identity = str(UUID(str(identity_id)))
    job = str(UUID(str(job_id)))
    with postgres_db.connect(readonly=True) as connection:
        row = connection.execute(
            """SELECT j.state, j.last_error_code, j.payload->>'revision',
                      evidence.detail
               FROM oap_runtime_jobs j
               LEFT JOIN LATERAL (
                   SELECT r.detail FROM oap_runtime_receipts r
                   WHERE r.job_id=j.job_id AND r.event_type='JOB_SUCCEEDED'
                   ORDER BY r.created_at DESC LIMIT 1
               ) evidence ON TRUE
               WHERE j.job_id=%s AND j.job_type='ENGINEERING_ACCEPTANCE'
                 AND j.payload->>'identity_id'=%s""",
            (job, identity),
        ).fetchone()
    if row is None:
        raise PermissionError("job_not_found_for_owner")
    expected_revision = str(row[2] or "")
    evidence = row[3] if isinstance(row[3], dict) else (
        json.loads(row[3]) if isinstance(row[3], str) else {}
    )
    if not isinstance(evidence, dict):
        evidence = {}
    execution = evidence.get("acceptance", {})
    native_task = evidence.get("native_task", {})
    if not isinstance(execution, dict):
        execution = {}
    if not isinstance(native_task, dict):
        native_task = {}
    state = str(row[0])
    # Old/stale or wrongly attributed success receipts cannot produce Green.
    matched_pass = (
        state == "SUCCEEDED"
        and len(expected_revision) == 40
        and execution.get("status") == "passed"
        and execution.get("revision") == expected_revision
        and evidence.get("worker_revision") == expected_revision
        and native_task.get("job_id") == job
        and native_task.get("job_type") == "ENGINEERING_ACCEPTANCE"
    )
    return {
        "job_id": job,
        "queue_state": state,
        "error_code": str(row[1] or ""),
        "test_status": (
            "passed" if matched_pass
            else "Failed" if state == "DEAD_LETTER"
            else "Unknown"
        ),
        "revision": expected_revision or "Unknown",
        "receipt_revision_matched": matched_pass,
        "independent_verification": False,
        "engineering_source_written": False,
        "production_approved": False,
        "human_authority_final": True,
    }
