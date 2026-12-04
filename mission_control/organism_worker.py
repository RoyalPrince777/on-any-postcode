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
from typing import Any

from . import (
    ai_behaviour,
    autonomy_levels,
    oap_core_autonomy,
    organism_autonomy,
    postgres_db,
    smi_auto,
    smi_github_failure_evidence,
    smi_runtime_autonomy,
)
from .organism_runtime import (
    JobLeaseLost,
    PostgresRuntimeStore,
    RuntimeJob,
    runtime_status,
)

Handler = Callable[[RuntimeJob], dict[str, Any]]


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
    oap_core_cycle = oap_core_autonomy.run_cycle()
    smi_cycle = smi_runtime_autonomy.run_cycle()
    organism_cycle = organism_autonomy.run_cycle()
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
    if github_evidence.get("latest_failure", {}).get("ready"):
        github_evidence["latest_failure"]["swot_intelligence"] = (
            smi_auto.evidence_swot_for_failed_build(github_evidence["latest_failure"])
        )
    # Captain ALL IN continuity: automatically inspect the approved mission PRs
    # on this existing five-minute health cycle. No buttons, extra job type or
    # autonomous GitHub writes. Completed source CI selects next target proof,
    # not release approval.
    if github_token:
        mission_continuity = []
        for pr_number in smi_github_failure_evidence.MISSION_PR_CHECKS:
            entry = smi_github_failure_evidence.inspect_mission_continuity(
                pr_number, token=github_token,
            )
            if (entry.get("next_move") == "inspect_failed_ci"
                    and entry.get("failed_run_id") and entry.get("head_sha")):
                failure = smi_github_failure_evidence.inspect_failed_run(
                    entry["failed_run_id"], token=github_token,
                    expected_head=entry["head_sha"],
                )
                if failure.get("ready"):
                    log_analysis = smi_github_failure_evidence.inspect_failed_job_logs(
                        failure, token=github_token,
                    )
                    # Reading a log is not proof that its cause was identified.
                    classified = (
                        log_analysis.get("ready") is True
                        and log_analysis.get("classified") is True
                    )
                    swot = smi_auto.evidence_swot_for_failed_build(
                        {**failure, "log_analysis": log_analysis},
                    )
                    entry = {**entry, "automatic_failure_diagnosis": {
                        "failed_jobs": len(failure.get("failed_jobs", ())),
                        "log_categories": log_analysis.get("log_categories", ()),
                        "log_evidence_retrieved": log_analysis.get("ready") is True,
                        "classification": log_analysis.get("classification", "unknown"),
                        # Pattern classification is evidence, not confirmed causation.
                        "category_detected": classified,
                        "verified": False,
                        "root_cause_verified": False,
                        "repair_authorized": False,
                        "next_safe_action": (
                            swot.get("next_action") if swot.get("ready") is True
                            else "Review unclassified failure before proposing a fix."
                        ),
                    }}
            # Existing SMI AI Behaviour selects review depth; it does not
            # certify checks, learn autonomously or authorise a repair.
            behaviour = ai_behaviour.review_checks_for(
                "7" if entry.get("next_move") == "inspect_failed_ci" else "3"
            )
            entry = {**entry, "behaviour_review": {
                "truth": (
                    "CI_VERIFIED" if entry.get("ci_proven") is True
                    else "BLOCKED" if entry.get("next_move") == "inspect_failed_ci"
                    else "UNKNOWN"
                ),
                "thinking_depth": behaviour["thinking_depth"],
                "selected_checks": behaviour["selected_checks"],
                "checks_executed": False,
                "independent_agent_executed": False,
                "repair_authorized": False,
                "human_authority_final": True,
            }}
            entry["specialist_alliance"] = smi_auto.mission_continuity_alliance(entry)
            mission_continuity.append(entry)
        github_evidence = {
            **github_evidence,
            "mission_continuity": tuple(mission_continuity),
            "captain_next_move": next(
                (entry["next_move"] for entry in mission_continuity
                 if entry.get("next_move") == "inspect_failed_ci"),
                next((entry["next_move"] for entry in mission_continuity
                      if entry.get("ci_proven") is True),
                     "await_exact_head_evidence"),
            ),
            "captain_automatic_observation": True,
            "captain_code_execution": False,
        }
    return {
        "kind": "runtime_health_probe",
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


HANDLERS: dict[str, Handler] = {
    "RUNTIME_HEARTBEAT": _heartbeat_job,
    "RUNTIME_HEALTH_PROBE": _health_probe,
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


def _record_failure(store: PostgresRuntimeStore, job: RuntimeJob, worker_id: str, *, error_code: str) -> str:
    """A fenced attempt must not stop the worker or overwrite its successor."""
    try:
        return store.fail(job, worker_id, error_code=error_code)
    except JobLeaseLost:
        _log("runtime_job_lease_lost", job_id=job.job_id, job_type=job.job_type)
        return "LEASE_LOST"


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
        "OAP_WORKER_RECOVERY_SECONDS", 30.0, 10.0, 300.0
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
    last_job_id: str | None = None
    store.heartbeat(worker_id, status="ACTIVE", revision=revision)
    _log(
        "runtime_worker_started",
        worker_id=worker_id,
        revision=revision,
        independent_authority=False,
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
                blocked = store.recover_ant_dependencies()
                if blocked:
                    _log("ant_dependencies_dead_lettered", count=blocked)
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
                stop_event.wait(poll_seconds)
                continue
            last_job_id = job.job_id
            handler = HANDLERS.get(job.job_type)
            if handler is None:
                state = _record_failure(store, job, worker_id, error_code="handler_not_allowlisted")
                _log(
                    "runtime_job_failed",
                    job_id=job.job_id,
                    job_type=job.job_type,
                    state=state,
                )
                continue

            autonomy_decision = autonomy_levels.evaluate_runtime_job(job.job_type)
            if not autonomy_decision["allowed"]:
                state = _record_failure(store, job, worker_id, error_code="autonomy_policy_blocked")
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
                started = time.monotonic_ns()
                result = handler(job)
                if "ant_mission" in job.payload:
                    result = {**result, "ant_workload": {
                        "mission": job.payload["ant_mission"],
                        "batch": job.payload.get("ant_batch"),
                        "index": job.payload.get("ant_index"),
                        "elapsed_ns": time.monotonic_ns() - started,
                        "attempt": job.attempts,
                        "revision": revision,
                        "worker": worker_id,
                    }}
                if result.get("consequential_action") is not False:
                    raise PermissionError("runtime handler crossed authority boundary")
                store.complete(job, worker_id, result)
                _log(
                    "runtime_job_succeeded",
                    job_id=job.job_id,
                    job_type=job.job_type,
                    autonomy_level=autonomy_decision["configured_level"],
                    a4_supervision_required=autonomy_decision["supervision_required"],
                )
            except JobLeaseLost:
                # Another attempt owns the job; no success or failure receipt
                # may be written by this stale attempt.
                _log("runtime_job_lease_lost", job_id=job.job_id, job_type=job.job_type)
                continue
            except Exception as exc:  # noqa: BLE001 - failure becomes retry/DLQ receipt.
                error_code = f"{type(exc).__name__.casefold()}"[:120]
                state = _record_failure(store, job, worker_id, error_code=error_code)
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
