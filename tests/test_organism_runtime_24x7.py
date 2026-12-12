from __future__ import annotations

from pathlib import Path

import pytest

from mission_control import organism_runtime, organism_worker
from mission_control.organism_runtime import RuntimeJob


def test_runtime_job_allowlist_cannot_be_used_as_execution_bypass():
    assert organism_runtime.ALLOWED_JOB_TYPES == {
        "RUNTIME_HEARTBEAT",
        "RUNTIME_HEALTH_PROBE",
        "ENGINEERING_ACCEPTANCE",
    }
    with pytest.raises(PermissionError, match="not allow-listed"):
        organism_runtime._job_type("promote_evolution_candidate")
    with pytest.raises(PermissionError, match="not allow-listed"):
        organism_runtime._job_type("deploy")


def test_retry_backoff_is_exponential_and_bounded():
    assert organism_runtime.retry_delay_seconds(1) == 5
    assert organism_runtime.retry_delay_seconds(2) == 10
    assert organism_runtime.retry_delay_seconds(3) == 20
    assert organism_runtime.retry_delay_seconds(8) == 640
    assert organism_runtime.retry_delay_seconds(20) == 640


def test_payload_digest_is_stable_and_payload_validation_fails_closed():
    left = organism_runtime.payload_digest({"b": 2, "a": 1})
    right = organism_runtime.payload_digest({"a": 1, "b": 2})
    assert left == right
    assert len(left) == 64
    with pytest.raises(ValueError, match="valid JSON"):
        organism_runtime._payload({"bad": float("nan")})
    with pytest.raises(ValueError, match="too large"):
        organism_runtime._payload({"blob": "x" * 17000})


def test_runtime_schema_requires_explicit_human_invocation(monkeypatch):
    monkeypatch.setattr(
        organism_runtime.postgres_db,
        "postgres_status",
        lambda: {"initialized": True},
    )
    with pytest.raises(RuntimeError, match="Explicit human approval"):
        organism_runtime.init_runtime_schema()


def test_runtime_status_fails_closed_when_base_database_is_not_ready(monkeypatch):
    monkeypatch.setattr(
        organism_runtime.postgres_db,
        "postgres_status",
        lambda: {"initialized": False},
    )
    status = organism_runtime.runtime_status()
    assert status["ready"] is False
    assert status["schema_ready"] is False
    assert status["worker_fresh"] is False
    assert status["error"] == "base_postgres_not_ready"
    assert status["consequential_execution"] is False


def test_worker_refuses_to_start_without_verified_runtime_schema(monkeypatch):
    monkeypatch.setattr(
        organism_worker,
        "runtime_status",
        lambda: {"schema_ready": False, "error": "runtime_schema_pending"},
    )
    assert organism_worker.run() == 2


def test_worker_handlers_are_bounded_nonconsequential(monkeypatch):
    job = RuntimeJob(
        job_id="00000000-0000-0000-0000-000000000001",
        job_type="RUNTIME_HEARTBEAT",
        payload={},
        attempts=1,
        max_attempts=5,
        idempotency_key="test",
    )
    heartbeat = organism_worker._heartbeat_job(job)
    assert heartbeat["consequential_action"] is False

    monkeypatch.setattr(
        organism_worker.postgres_db,
        "postgres_status",
        lambda: {"initialized": False},
    )
    health = organism_worker._health_probe(job)
    assert health["consequential_action"] is False
    assert health["database_ready"] is False
    assert health["human_authority_present"] is False


def test_runtime_migration_contains_durable_queue_recovery_and_receipts():
    sql = "\n".join(organism_runtime.RUNTIME_SCHEMA_STATEMENTS)
    assert "oap_runtime_jobs" in sql
    assert "oap_runtime_workers" in sql
    assert "oap_runtime_schedules" in sql
    assert "oap_runtime_dead_letters" in sql
    assert "oap_runtime_receipts" in sql
    assert "DEAD_LETTER" in sql
    assert len(organism_runtime.RUNTIME_MIGRATION_CHECKSUM) == 64


def test_free_mode_does_not_provision_a_paid_background_worker():
    content = Path("render.yaml").read_text()
    assert "type: worker" not in content
    assert "name: oap-organism-runtime" not in content
    assert "name: oap-smi" in content
    assert "plan: free" in content
    assert "runtime: image" in content
    assert 'value: "smi_gateway:app"' in content


def test_continuous_checkpoint_defaults_to_21_seconds(monkeypatch):
    monkeypatch.delenv("OAP_WORKER_RECOVERY_SECONDS", raising=False)
    assert organism_worker._positive_seconds(
        "OAP_WORKER_RECOVERY_SECONDS", organism_worker.CONTINUOUS_CHECKPOINT_SECONDS, 10, 300
    ) == 21


def test_execution_evidence_rejects_unknown_revision(monkeypatch):
    def forbidden(**kwargs):
        pytest.fail("unknown revision must not query the database")

    monkeypatch.setattr(organism_runtime.postgres_db, "connect", forbidden)
    result = organism_runtime.worker_execution_evidence("worker", "device-local")
    assert result["status"] == "Unknown"
    assert result["engineering_execution_verified"] is False


@pytest.mark.parametrize("row, expected", [
    (None, "Unknown"),
    (("worker", None), "Unknown"),
    (("worker", "job-123"), "Verified"),
])
def test_execution_evidence_requires_receipt(monkeypatch, row, expected):
    from contextlib import contextmanager

    class Connection:
        def execute(self, sql, parameters):
            assert parameters == ("worker", "a" * 40)
            assert "r.detail->>'worker_revision'=w.revision" in sql
            assert "r.worker_id=w.worker_id" in sql
            assert "JOB_SUCCEEDED" in sql
            return self

        def fetchone(self):
            return row

    @contextmanager
    def connect(*, readonly):
        assert readonly
        yield Connection()

    monkeypatch.setattr(organism_runtime.postgres_db, "connect", connect)
    result = organism_runtime.worker_execution_evidence("worker", "a" * 40)
    assert result["status"] == expected
    assert result["job_receipt_verified"] is (expected == "Verified")
    assert result["engineering_execution_verified"] is False


@pytest.mark.parametrize("gap, restart, age, expected", [
    (21, False, 2, True),
    (30, False, 2, False),
    (21, True, 2, False),
    (21, False, 30, False),
    (0, False, 2, False),
])
def test_recovery_checkpoint_requires_fresh_same_session_sequence(
    monkeypatch, gap, restart, age, expected,
):
    from contextlib import contextmanager
    from datetime import UTC, datetime, timedelta

    now = datetime.now(UTC)
    rows = [
        ({"session_id": "b" * 32 if restart and i == 3 else "a" * 32,
          "sequence": 7 - i, "target_seconds": 21},
         now - timedelta(seconds=age + i * gap), age + i * gap)
        for i in range(7)
    ]

    class Connection:
        def execute(self, sql, parameters):
            assert parameters == ("worker", "c" * 40)
            assert "r.detail->>'worker_revision'=w.revision" in sql
            assert "RECOVERY_CHECKPOINT" in sql
            return self

        def fetchall(self):
            return rows

    @contextmanager
    def connect(*, readonly):
        assert readonly
        yield Connection()

    monkeypatch.setattr(organism_runtime.postgres_db, "connect", connect)
    evidence = organism_runtime.recovery_checkpoint_evidence("worker", "c" * 40)
    assert evidence["observed_cadence"] is expected
    assert evidence["full_organism_verified"] is False


def test_worker_restart_resets_receipt_eligibility_boundary(monkeypatch):
    from contextlib import contextmanager

    calls = []

    class Connection:
        def execute(self, sql, parameters):
            calls.append((sql, parameters))

        def commit(self):
            pass

    @contextmanager
    def connect():
        yield Connection()

    monkeypatch.setattr(organism_runtime.postgres_db, "connect", connect)
    store = organism_runtime.PostgresRuntimeStore()
    store.heartbeat("worker", revision="a" * 40, new_session=True)
    store.heartbeat("worker", revision="a" * 40)
    assert "started_at=CASE WHEN %s" in calls[0][0]
    assert calls[0][1][-1] is True
    assert calls[1][1][-1] is False


def test_runtime_idempotency_conflict_never_reuses_different_work():
    """A reused key with changed job content is not a successful enqueue."""

    class ConflictConnection:
        def execute(self, sql, parameters):
            assert "ON CONFLICT (idempotency_key) DO UPDATE" in sql
            for field in ("job_type", "payload", "priority", "max_attempts"):
                assert f"oap_runtime_jobs.{field} = EXCLUDED.{field}" in sql
            assert parameters[2] == "same-key"
            return self

        def fetchone(self):
            # PostgreSQL returns no row when the conflict WHERE rejects a mismatch.
            return None

    with pytest.raises(ValueError, match="idempotency_key_payload_conflict"):
        organism_runtime.PostgresRuntimeStore._enqueue_in_connection(
            ConflictConnection(), "RUNTIME_HEARTBEAT", {"work": "changed"},
            "same-key", 100, 5,
        )


def test_runtime_idempotency_same_request_retains_existing_job():
    """Matching work keeps its original durable job, without a second queue."""

    class ExistingConnection:
        def execute(self, sql, parameters):
            assert parameters[2] == "same-key"
            assert "oap_runtime_jobs.payload = EXCLUDED.payload" in sql
            return self

        def fetchone(self):
            return ("00000000-0000-4000-8000-000000000001",)

    assert organism_runtime.PostgresRuntimeStore._enqueue_in_connection(
        ExistingConnection(), "RUNTIME_HEARTBEAT", {"work": "same"},
        "same-key", 100, 5,
    ) == "00000000-0000-4000-8000-000000000001"


def test_runtime_completion_fences_expired_or_reclaimed_attempt(monkeypatch):
    from contextlib import contextmanager

    job = RuntimeJob(
        job_id="00000000-0000-4000-8000-000000000001",
        job_type="RUNTIME_HEARTBEAT", payload={}, attempts=1,
        max_attempts=5, idempotency_key="lease-fence",
    )

    class ExpiredConnection:
        def execute(self, sql, parameters):
            assert "attempts=%s AND lease_expires_at > CURRENT_TIMESTAMP" in sql
            assert parameters == (job.job_id, "worker", job.attempts)
            return self

        def fetchone(self):
            # DB rejects the old attempt or the expired lease.
            return None

        def commit(self):
            pytest.fail("lost lease must never commit a success receipt")

    @contextmanager
    def connect():
        yield ExpiredConnection()

    monkeypatch.setattr(organism_runtime.postgres_db, "connect", connect)
    with pytest.raises(RuntimeError, match="job lease lost before completion"):
        organism_runtime.PostgresRuntimeStore().complete(job, "worker", {})


def test_runtime_failure_fences_expired_or_reclaimed_attempt(monkeypatch):
    from contextlib import contextmanager

    job = RuntimeJob(
        job_id="00000000-0000-4000-8000-000000000001",
        job_type="RUNTIME_HEARTBEAT", payload={}, attempts=1,
        max_attempts=5, idempotency_key="lease-fence",
    )

    class ExpiredConnection:
        def execute(self, sql, parameters):
            assert "attempts=%s AND lease_expires_at > CURRENT_TIMESTAMP" in sql
            assert parameters == (job.job_id, "worker", job.attempts)
            return self

        def fetchone(self):
            return None

        def commit(self):
            pytest.fail("lost lease must never commit a retry or dead-letter receipt")

    @contextmanager
    def connect():
        yield ExpiredConnection()

    monkeypatch.setattr(organism_runtime.postgres_db, "connect", connect)
    with pytest.raises(RuntimeError, match="job lease lost before failure recording"):
        organism_runtime.PostgresRuntimeStore().fail(
            job, "worker", error_code="failed",
        )
