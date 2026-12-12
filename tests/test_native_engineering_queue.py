"""Focused SMI first-party engineering queue and authority regressions."""
import pytest

from mission_control import (
    engineering_dispatch,
    offline_engineering_acceptance,
    organism_worker,
)
from mission_control.organism_runtime import RuntimeJob

IDENTITY = "11111111-1111-4111-8111-111111111111"


def _job(*, attempts=1, max_attempts=1, source="organiser"):
    return RuntimeJob(
        job_id="00000000-0000-4000-8000-000000000001",
        job_type="ENGINEERING_ACCEPTANCE",
        payload={"source": source, "identity_id": IDENTITY,
                 "revision": "a" * 40,
                 "tests": ["tests/test_engineering_dispatch.py", "tests/test_offline_engineering_acceptance.py"]},
        attempts=attempts,
        max_attempts=max_attempts,
        idempotency_key="acceptance-test",
    )


def test_queue_denies_cloud_environment_before_db(monkeypatch):
    monkeypatch.setenv("OAP_LOCAL_MODE", "false")
    with pytest.raises(PermissionError, match="first_party_local_mode_required"):
        engineering_dispatch.queue_offline_acceptance(
            identity_id=IDENTITY, test_spec="tests/test_engineering_dispatch.py",
        )


def test_queue_rejects_arbitrary_test_path(monkeypatch):
    monkeypatch.setenv("OAP_LOCAL_MODE", "true")
    with pytest.raises(PermissionError, match="engineering_scope_not_preapproved"):
        engineering_dispatch.queue_offline_acceptance(
            identity_id=IDENTITY, test_spec="../unsafe.py",
        )


def test_native_worker_runs_bounded_acceptance_without_source_authority(monkeypatch):
    monkeypatch.setenv("OAP_LOCAL_MODE", "true")
    captured = {}

    def fake_acceptance(**kwargs):
        captured.update(kwargs)
        return {"status": "passed", "revision": "a" * 40}

    monkeypatch.setattr(offline_engineering_acceptance, "run_local_acceptance", fake_acceptance)
    result = organism_worker._engineering_acceptance_job(_job())
    assert captured["timeout_seconds"] == 15
    assert captured["tests"] == ("tests/test_engineering_dispatch.py", "tests/test_offline_engineering_acceptance.py")
    assert result["acceptance"]["status"] == "passed"
    assert result["engineering_execution_verified"] is False
    assert result["source_modified"] is False if "source_modified" in result else result["engineering_source_written"] is False
    assert result["consequential_action"] is False
    assert result["commander_independently_verified"] is False
    assert result["production_approved"] is False


def test_native_worker_denies_implicit_retries(monkeypatch):
    monkeypatch.setenv("OAP_LOCAL_MODE", "true")
    with pytest.raises(PermissionError, match="retry"):
        organism_worker._engineering_acceptance_job(_job(attempts=2))


def test_native_worker_denies_untrusted_dispatch_source(monkeypatch):
    monkeypatch.setenv("OAP_LOCAL_MODE", "true")
    with pytest.raises(PermissionError, match="source"):
        organism_worker._engineering_acceptance_job(_job(source="chat_unapproved"))


def test_native_worker_denies_cloud_before_test_execution(monkeypatch):
    monkeypatch.setenv("OAP_LOCAL_MODE", "false")
    def forbidden(**kwargs):
        pytest.fail("Cloud worker must never execute local acceptance")
    monkeypatch.setattr(offline_engineering_acceptance, "run_local_acceptance", forbidden)
    with pytest.raises(PermissionError, match="first_party_local_mode_required"):
        organism_worker._engineering_acceptance_job(_job())


@pytest.mark.parametrize(
    ("status", "revision"),
    (
        ("failed", "a" * 40),
        ("timeout", "a" * 40),
        ("passed", "b" * 40),
    ),
)
def test_native_failed_or_wrong_revision_acceptance_never_reports_success(
    monkeypatch, status, revision,
):
    monkeypatch.setenv("OAP_LOCAL_MODE", "true")
    monkeypatch.setattr(
        offline_engineering_acceptance,
        "run_local_acceptance",
        lambda **kwargs: {"status": status, "revision": revision},
    )
    with pytest.raises(
        offline_engineering_acceptance.EngineeringGateError,
        match="offline_engineering_acceptance_not_passed",
    ):
        organism_worker._engineering_acceptance_job(_job())


@pytest.mark.parametrize(
    ("state", "evidence", "expected_status"),
    (
        (
            "SUCCEEDED",
            {
                "acceptance": {"status": "passed", "revision": "a" * 40},
                "worker_revision": "a" * 40,
                "native_task": {
                    "job_id": "00000000-0000-4000-8000-000000000001",
                    "job_type": "ENGINEERING_ACCEPTANCE",
                },
            },
            "passed",
        ),
        (
            "SUCCEEDED",
            {
                "acceptance": {"status": "failed", "revision": "a" * 40},
                "worker_revision": "a" * 40,
                "native_task": {
                    "job_id": "00000000-0000-4000-8000-000000000001",
                    "job_type": "ENGINEERING_ACCEPTANCE",
                },
            },
            "Unknown",
        ),
        (
            "SUCCEEDED",
            {
                "acceptance": {"status": "passed", "revision": "a" * 40},
                "worker_revision": "b" * 40,
                "native_task": {
                    "job_id": "00000000-0000-4000-8000-000000000001",
                    "job_type": "ENGINEERING_ACCEPTANCE",
                },
            },
            "Unknown",
        ),
        (
            "SUCCEEDED",
            {
                "acceptance": {"status": "passed", "revision": "a" * 40},
                "worker_revision": "a" * 40,
                "native_task": {
                    "job_id": "00000000-0000-4000-8000-000000000002",
                    "job_type": "ENGINEERING_ACCEPTANCE",
                },
            },
            "Unknown",
        ),
        ("SUCCEEDED", {}, "Unknown"),
        ("SUCCEEDED", [], "Unknown"),
        ("DEAD_LETTER", {}, "Failed"),
        ("QUEUED", {}, "Unknown"),
    ),
)
def test_owner_scoped_engineering_receipt_requires_real_matching_worker_evidence(
    monkeypatch, state, evidence, expected_status,
):
    from contextlib import contextmanager

    from mission_control import postgres_db

    job_id = "00000000-0000-4000-8000-000000000001"

    class Connection:
        def execute(self, query, values):
            assert "j.payload->>'identity_id'=%s" in query
            assert "j.payload->>'revision'" in query
            assert "r.event_type='JOB_SUCCEEDED'" in query
            assert values == (job_id, IDENTITY)
            return self

        def fetchone(self):
            return (
                state,
                "engineeringgateerror" if state == "DEAD_LETTER" else None,
                "a" * 40,
                evidence,
            )

    @contextmanager
    def connect(*, readonly=False):
        assert readonly
        yield Connection()

    monkeypatch.setattr(postgres_db, "connect", connect)
    result = engineering_dispatch.offline_acceptance_status(
        identity_id=IDENTITY,
        job_id=job_id,
    )
    assert result["queue_state"] == state
    assert result["test_status"] == expected_status
    assert result["receipt_revision_matched"] is (expected_status == "passed")
    assert result["independent_verification"] is False
    assert result["production_approved"] is False


def test_latest_owner_scoped_native_job_uses_existing_receipt(monkeypatch):
    from contextlib import contextmanager

    from mission_control import postgres_db

    seen = []
    job_id = "22222222-2222-4222-8222-222222222222"

    class Connection:
        def execute(self, statement, values):
            assert "job_type='ENGINEERING_ACCEPTANCE'" in statement
            assert "payload->>'identity_id'=%s" in statement
            assert "ORDER BY created_at DESC" in statement
            assert values == (IDENTITY,)
            seen.append("owner_query")
            return self

        def fetchone(self):
            return (job_id,)

    @contextmanager
    def connect(*, readonly=False):
        assert readonly
        yield Connection()

    monkeypatch.setattr(postgres_db, "connect", connect)
    monkeypatch.setattr(
        engineering_dispatch,
        "offline_acceptance_status",
        lambda *, identity_id, job_id: {
            "queue_state": "DEAD_LETTER",
            "test_status": "Failed",
            "job_id": job_id,
            "owner": identity_id,
        },
    )
    result = engineering_dispatch.latest_offline_acceptance_status(
        identity_id=IDENTITY,
    )
    assert seen == ["owner_query"]
    assert result["owner"] == IDENTITY
    assert result["job_id"] == job_id
    assert result["test_status"] == "Failed"


def test_missing_native_job_is_unknown_not_green(monkeypatch):
    from contextlib import contextmanager

    from mission_control import postgres_db

    class Connection:
        def execute(self, statement, values):
            assert values == (IDENTITY,)
            return self

        def fetchone(self):
            return None

    @contextmanager
    def connect(*, readonly=False):
        assert readonly
        yield Connection()

    monkeypatch.setattr(postgres_db, "connect", connect)
    assert engineering_dispatch.latest_offline_acceptance_status(
        identity_id=IDENTITY,
    ) == {
        "queue_state": "Unknown",
        "test_status": "Unknown",
        "independent_verification": False,
    }
