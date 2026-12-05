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
