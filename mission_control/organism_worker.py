"""Always-on OAP organism worker with graceful shutdown and bounded handlers."""
from __future__ import annotations

import json
import os
import signal
import socket
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from . import (
    autonomy_levels,
    founder_kernel_execution,
    oap_core_autonomy,
    oap_inference_gateway,
    organism,
    organism_autonomy,
    postgres_db,
    smi_auto,
    smi_github_failure_evidence,
    smi_recursive_improvement,
    smi_runtime_autonomy,
)
from .organism_runtime import PostgresRuntimeStore, RuntimeJob, runtime_status

Handler = Callable[[RuntimeJob], dict[str, Any]]
CONTINUOUS_CHECKPOINT_SECONDS = 21.0


def _heartbeat_job(job: RuntimeJob) -> dict[str, Any]:
    del job
    return {
        "kind": "organism_heartbeat",
        "observed_at": datetime.now(UTC).isoformat(),
        "oap_core_autonomy": oap_core_autonomy.status(),
        "smi_autonomy": smi_runtime_autonomy.status(),
        "organism_autonomy": organism_autonomy.status(),
        "human_authority_final": True,
        "independent_execution": False,
        "consequential_action": False,
    }



def observe_engineering_receipt() -> dict:
    """Observe a bounded local engineering receipt; never approve or execute it."""
    import datetime as dt
    import re
    import stat

    result = {"ready": False, "status": "unknown", "read_only": True,
              "independent_execution": False, "independent_verification": False,
              "human_authority_final": True, "production_approved": False,
              "consequential_action": False}
    path = os.environ.get("OAP_SMI_ENGINEERING_RECEIPT", "").strip()
    if not path:
        return {**result, "reason": "not_configured"}
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(fd, "rb") as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                raise ValueError("not_regular")
            raw = handle.read(65537)
        if len(raw) > 65536:
            raise ValueError("too_large")
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get("schema") != "oap.engineering.evidence.v1" or data.get("mission") != "ebike-backend":
            raise ValueError("schema")
        if not isinstance(data.get("sourceSha256"), str) or not re.fullmatch(r"[a-f0-9]{64}", data["sourceSha256"]):
            raise ValueError("revision")
        step = data.get("step")
        if type(step) is not int or not 1 <= step <= 10:
            raise ValueError("step")
        if not isinstance(data.get("runId"), str) or not re.fullmatch(r"[a-f0-9]{32}", data["runId"]):
            raise ValueError("run_id")
        if data.get("status") not in ("failed", "blocked", "incomplete"):
            raise ValueError("status")
        finished = dt.datetime.fromisoformat(data["finishedAt"])
        age = (dt.datetime.now(dt.UTC) - finished).total_seconds()
        if age < -60 or age > 86400:
            return {**result, "reason": "stale_or_future_receipt"}
        expected = os.environ.get("OAP_SMI_ENGINEERING_SOURCE_SHA256", "").strip()
        if expected and expected != data["sourceSha256"]:
            return {**result, "reason": "revision_mismatch"}
        checks = data.get("checks")
        if not isinstance(checks, list) or not 1 <= len(checks) <= 40:
            raise ValueError("checks")
        safe_checks = []
        for check in checks:
            if not isinstance(check, dict) or not isinstance(check.get("name"), str) or not re.fullmatch(r"[a-z0-9_-]{1,80}", check["name"]) or check.get("status") not in ("passed", "failed", "blocked"):
                raise ValueError("check")
            safe_checks.append({"name": check["name"], "status": check["status"]})
        status = "failed" if data.get("sourceChangedDuringRun") or any(c["status"] == "failed" for c in safe_checks) else "blocked" if any(c["status"] == "blocked" for c in safe_checks) else "incomplete"
        return {**result, "ready": True, "status": status, "mission": "ebike-backend", "step": step, "run_id": data["runId"], "source_sha256": data["sourceSha256"], "revision_matched": bool(expected), "checks": safe_checks, "reason": "observed_untrusted_receipt"}
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError):
        return {**result, "reason": "receipt_unavailable_or_invalid"}


def _health_probe(job: RuntimeJob) -> dict[str, Any]:
    del job
    database = postgres_db.postgres_status()
    human_authority_present = False
    if database.get("initialized"):
        with postgres_db.connect(readonly=True) as connection:
            human_authority_present = (
                connection.execute(
                    """SELECT 1 FROM oap_identities i
                       JOIN oap_identity_roles ir ON ir.identity_id=i.identity_id
                       JOIN oap_roles r ON r.role_id=ir.role_id
                       JOIN oap_role_permissions rp ON rp.role_id=r.role_id
                       WHERE i.status='ACTIVE'
                         AND i.identity_type='HUMAN_AUTHORITY'
                         AND r.authority_level=0
                         AND rp.permission_id='APPROVE_RECOMMENDATION'
                       LIMIT 1"""
                ).fetchone()
                is not None
            )
    stage_receipts = []

    def execute_stage(name, action):
        started = time.monotonic_ns()
        outcome = action()
        stage_receipts.append({
            "stage": name,
            "duration_ns": time.monotonic_ns() - started,
            "returned": True,
            "independently_verified": False,
        })
        return outcome

    oap_core_cycle = execute_stage("oap_core", oap_core_autonomy.run_cycle)
    smi_cycle = execute_stage("smi", smi_runtime_autonomy.run_cycle)
    organism_cycle = execute_stage("organism", organism_autonomy.run_cycle)
    organism_cycle["native_anatomy_evidence"] = organism_autonomy.native_anatomy_evidence(
        organism_cycle, smi_cycle,
    )
    if "physiology_evidence" in organism_cycle:
        organism_cycle["physiology_evidence"] = {
            **organism_cycle["physiology_evidence"],
            "systems": organism_cycle["native_anatomy_evidence"]["physiology_systems"],
        }
    chart = organism.master_anatomy_review()
    organism_cycle["master_anatomy_review"] = {
        "reference": chart["reference"],
        "brain_registry_matches": len(chart["brain_registry_matches"]),
        "brain_mapping_gaps": len(chart["brain_mapping_gaps"]),
        "other_sections_mapping": chart["other_sections_mapping"],
        "dynamic_anatomy_alignment": chart["dynamic_anatomy_alignment"],
        "full_organism_verified": False,
    }
    # Read-only GitHub observation piggybacks on the existing scheduled
    # health probe; no new job type, scheduler or elevated authority.
    # A dedicated least-privilege read token is required to activate it.
    github_token = os.environ.get("OAP_SMI_GITHUB_READ_TOKEN", "").strip()
    github_evidence = {"ready": False, "error": "not_configured",
                       "read_only": True, "consequential_action": False}
    if github_token:
        github_evidence = smi_github_failure_evidence.discover_recent_failed_runs(
            token=github_token,
        )
        if (github_evidence.get("ready") and github_evidence.get("current_failure")
                and github_evidence.get("run_ids")):
            github_evidence = {
                **github_evidence,
                "latest_failure": smi_github_failure_evidence.inspect_failed_run(
                    github_evidence["run_ids"][0], token=github_token,
                ),
            }
    if github_evidence.get("latest_failure", {}).get("ready"):
        github_evidence["latest_failure"]["log_analysis"] = (
            smi_github_failure_evidence.inspect_failed_job_logs(
                github_evidence["latest_failure"], token=github_token,
            )
        )
        github_evidence["latest_failure"]["swot_intelligence"] = (
            smi_auto.evidence_swot_for_failed_build(github_evidence["latest_failure"])
        )
    local_model = oap_inference_gateway.probe_local(force=True)
    return {
        "kind": "runtime_health_probe",
        "native_stage_receipts": stage_receipts,
        "mission_protocol_keeper": smi_auto.mission_protocol_keeper(),
        **smi_recursive_improvement.recovery_intelligence_snapshot(),
        "local_model_evidence": {
            "reachable": local_model.get("reachable") is True,
            "model_available": local_model.get("model_available") is True,
            "inference_execution_verified": False,
            "local_response_check": oap_inference_gateway.probe_native_inference(local_model),
            "engineering_execution_verified": False,
        },
        "engineering_receipt": observe_engineering_receipt(),
        "engineering_handoff": founder_kernel_execution.status(),
        "database_ready": bool(database.get("initialized")),
        "human_authority_present": human_authority_present,
        "oap_core_autonomy": oap_core_cycle,
        "smi_autonomy": smi_cycle,
        "organism_autonomy": organism_cycle,
        "github_failure_evidence": github_evidence,
        "human_authority_final": True,
        "independent_execution": False,
        "consequential_action": False,
    }


def _engineering_acceptance_job(job: RuntimeJob) -> dict[str, Any]:
    """One queued offline test mission; never edits source or approves release."""
    import re

    from .engineering_dispatch import OFFLINE_TEST_SCOPE
    from .offline_engineering_acceptance import (
        EngineeringGateError,
        run_local_acceptance,
    )

    if os.environ.get("OAP_LOCAL_MODE", "").strip().lower() not in {"true", "1", "yes"}:
        raise PermissionError("first_party_local_mode_required")
    if job.attempts != 1 or job.max_attempts != 1:
        raise PermissionError("engineering_test_retry_forbidden")
    payload = job.payload
    if payload.get("source") != "organiser":
        raise PermissionError("unauthorised_engineering_job_source")
    identity = str(UUID(str(payload.get("identity_id", ""))))
    revision = payload.get("revision", "")
    tests = payload.get("tests")
    if not isinstance(revision, str) or not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise PermissionError("exact_revision_required")
    if not isinstance(tests, list) or not 1 <= len(tests) <= 6 or len(set(map(str, tests))) != len(tests):
        raise PermissionError("bounded_tests_required")
    if any(not isinstance(item, str) or not re.fullmatch(r"tests/test_[a-z0-9_]{1,90}\.py", item) for item in tests):
        raise PermissionError("unapproved_test_path")
    if tuple(tests) != OFFLINE_TEST_SCOPE:
        raise PermissionError("engineering_scope_not_preapproved")
    workspace = Path(__file__).resolve().parents[1]
    acceptance = run_local_acceptance(
        workspace=str(workspace), expected_revision=revision,
        tests=tuple(tests), timeout_seconds=15,
    )
    # A test failure or timeout must NOT become a durable JOB_SUCCEEDED receipt.
    # The worker catches this and records a one-attempt DEAD_LETTER instead.
    if (
        not isinstance(acceptance, dict)
        or acceptance.get("status") != "passed"
        or acceptance.get("revision") != revision
    ):
        raise EngineeringGateError("offline_engineering_acceptance_not_passed")
    return {
        "kind": "offline_engineering_acceptance",
        "requester_id": identity,
        "acceptance": acceptance,
        "test_status": acceptance.get("status", "unknown"),
        "engineering_source_written": False,
        "engineering_execution_verified": False,
        "commander_independently_verified": False,
        "guardian_hrm_approved": False,
        "production_approved": False,
        "human_authority_final": True,
        "independent_execution": False,
        "consequential_action": False,
    }


HANDLERS: dict[str, Handler] = {
    "RUNTIME_HEARTBEAT": _heartbeat_job,
    "RUNTIME_HEALTH_PROBE": _health_probe,
    "ENGINEERING_ACCEPTANCE": _engineering_acceptance_job,
}


def _log(event: str, **values: object) -> None:
    payload = {"event": event, **values}
    print(json.dumps(payload, sort_keys=True, separators=(",", ":")), flush=True)


def _worker_id() -> str:
    configured = os.environ.get("OAP_WORKER_ID", "").strip()
    if configured:
        return configured[:120]
    return f"{socket.gethostname()}:{os.getpid()}"[:120]


def _positive_seconds(name: str, default: float, minimum: float, maximum: float) -> float:
    try:
        value = float(os.environ.get(name, str(default)))
    except ValueError:
        value = default
    return min(maximum, max(minimum, value))


def run() -> int:
    """Run until SIGTERM/SIGINT; finish the current bounded job before exit."""
    status = runtime_status()
    if not status.get("schema_ready"):
        _log("runtime_worker_refused", reason=status.get("error", "runtime_schema_not_ready"))
        return 2

    store = PostgresRuntimeStore()
    worker_id = _worker_id()
    revision = os.environ.get(
        "RENDER_GIT_COMMIT", os.environ.get("OAP_ENV_REVISION", "unknown")
    )[:120]
    poll_seconds = _positive_seconds("OAP_WORKER_POLL_SECONDS", 2.0, 0.5, 30.0)
    heartbeat_seconds = _positive_seconds(
        "OAP_WORKER_HEARTBEAT_SECONDS", 15.0, 5.0, 60.0
    )
    scheduler_seconds = _positive_seconds(
        "OAP_WORKER_SCHEDULER_SECONDS", 5.0, 1.0, 60.0
    )
    recovery_seconds = _positive_seconds(
        "OAP_WORKER_RECOVERY_SECONDS", CONTINUOUS_CHECKPOINT_SECONDS, 10.0, 300.0
    )
    lease_seconds = int(
        _positive_seconds("OAP_WORKER_LEASE_SECONDS", 60.0, 30.0, 300.0)
    )
    stop_event = threading.Event()

    def request_stop(signum: int, frame: object) -> None:
        del frame
        _log("runtime_worker_draining", worker_id=worker_id, signal=signum)
        stop_event.set()
        try:
            store.heartbeat(worker_id, status="DRAINING", revision=revision)
        except Exception:  # noqa: BLE001 - signal path must remain bounded.
            _log("runtime_worker_drain_heartbeat_failed", worker_id=worker_id)

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)

    last_heartbeat = 0.0
    last_scheduler = 0.0
    last_recovery = 0.0
    recovery_session = uuid4().hex
    recovery_sequence = 0
    last_job_id: str | None = None
    store.heartbeat(worker_id, status="ACTIVE", revision=revision, new_session=True)
    _log(
        "runtime_worker_started",
        worker_id=worker_id,
        revision=revision,
        independent_authority=False,
        checkpoint_seconds=recovery_seconds,
        allowed_job_types=sorted(HANDLERS),
        autonomy=autonomy_levels.status(),
        oap_core_autonomy=oap_core_autonomy.status(),
        smi_autonomy=smi_runtime_autonomy.status(),
        organism_autonomy=organism_autonomy.status(),
    )

    try:
        while not stop_event.is_set():
            now = time.monotonic()
            if now - last_heartbeat >= heartbeat_seconds:
                store.heartbeat(
                    worker_id,
                    status="ACTIVE",
                    revision=revision,
                    last_job_id=last_job_id,
                )
                last_heartbeat = now
                current_state = store.worker_state(worker_id)
                if current_state != "ACTIVE":
                    _log(
                        "runtime_worker_isolated",
                        worker_id=worker_id,
                        state=current_state or "UNKNOWN",
                    )
                    stop_event.set()
                    continue
            if now - last_recovery >= recovery_seconds:
                recovered = store.recover_stale()
                recovery_sequence += 1
                store.record_recovery_checkpoint(
                    worker_id, revision, recovery_session, recovery_sequence,
                    recovery_seconds, recovered,
                )
                if recovered:
                    _log("runtime_stale_leases_recovered", count=recovered)
                last_recovery = now
            if now - last_scheduler >= scheduler_seconds:
                scheduled = store.tick_scheduler()
                if scheduled:
                    _log("runtime_jobs_scheduled", count=scheduled)
                last_scheduler = now

            job = store.claim(worker_id, lease_seconds=lease_seconds)
            if job is None:
                # Do not sleep past the next due maintenance checkpoint while idle.
                now = time.monotonic()
                remaining = min(
                    poll_seconds,
                    max(0.0, last_heartbeat + heartbeat_seconds - now),
                    max(0.0, last_scheduler + scheduler_seconds - now),
                    max(0.0, last_recovery + recovery_seconds - now),
                )
                stop_event.wait(remaining)
                continue
            last_job_id = job.job_id
            handler = HANDLERS.get(job.job_type)
            if handler is None:
                state = store.fail(job, worker_id, error_code="handler_not_allowlisted")
                _log(
                    "runtime_job_failed",
                    job_id=job.job_id,
                    job_type=job.job_type,
                    state=state,
                )
                continue

            autonomy_decision = autonomy_levels.evaluate_runtime_job(job.job_type)
            if not autonomy_decision["allowed"]:
                state = store.fail(job, worker_id, error_code="autonomy_policy_blocked")
                _log(
                    "runtime_job_failed",
                    job_id=job.job_id,
                    job_type=job.job_type,
                    state=state,
                    error_code="autonomy_policy_blocked",
                    autonomy_level=autonomy_decision["configured_level"],
                    autonomy_reason=autonomy_decision["reason"],
                )
                continue

            try:
                started_at = datetime.now(UTC)
                started_tick = time.monotonic_ns()
                result = handler(job)
                finished_at = datetime.now(UTC)
                elapsed_ns = time.monotonic_ns() - started_tick
                if result.get("consequential_action") is not False:
                    raise PermissionError("runtime handler crossed authority boundary")
                # Attribute only the allowlisted handler, not observed external work.
                store.complete(job, worker_id, {
                    **result,
                    "worker_revision": revision,
                    "native_task": {
                        "job_id": job.job_id,
                        "job_type": job.job_type,
                        "worker_id": worker_id,
                        "started_at": started_at.isoformat(),
                        "finished_at": finished_at.isoformat(),
                        "duration_ns": elapsed_ns,
                        "execution_scope": ("bounded_engineering_acceptance" if job.job_type == "ENGINEERING_ACCEPTANCE" else "bounded_maintenance"),
                        "engineering_execution_verified": False,
                    },
                })
                _log(
                    "runtime_job_succeeded",
                    job_id=job.job_id,
                    job_type=job.job_type,
                    autonomy_level=autonomy_decision["configured_level"],
                    a4_supervision_required=autonomy_decision["supervision_required"],
                )
            except Exception as exc:  # noqa: BLE001 - failure becomes retry/DLQ receipt.
                error_code = f"{type(exc).__name__.casefold()}"[:120]
                state = store.fail(job, worker_id, error_code=error_code)
                _log(
                    "runtime_job_failed",
                    job_id=job.job_id,
                    job_type=job.job_type,
                    state=state,
                    error_code=error_code,
                )
    finally:
        try:
            store.heartbeat(
                worker_id,
                status="STOPPED",
                revision=revision,
                last_job_id=last_job_id,
            )
        finally:
            _log("runtime_worker_stopped", worker_id=worker_id)
    return 0


def main() -> None:
    raise SystemExit(run())


if __name__ == "__main__":
    main()
