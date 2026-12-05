"""Native SMI engineering acceptance: routing, authority and truthful receipts."""
from unittest.mock import patch

import app as app_module
from mission_control import (
    autonomy_levels,
    organism_runtime,
    organism_worker,
    web_security,
)


def _job(**overrides):
    payload = {
        "source": "organiser",
        "identity_id": "11111111-1111-4111-8111-111111111111",
        "revision": "a" * 40,
        "tests": ["tests/test_engineering_dispatch.py",
                  "tests/test_offline_engineering_acceptance.py"],
    }
    payload.update(overrides)
    return organism_runtime.RuntimeJob(
        job_id="22222222-2222-4222-8222-222222222222",
        job_type="ENGINEERING_ACCEPTANCE",
        payload=payload, attempts=1, max_attempts=1, idempotency_key="accept-1",
    )


def test_engineering_policy_allows_bounded_acceptance_only(monkeypatch):
    monkeypatch.setenv("OAP_AUTONOMY_LEVEL", "A3")
    assert autonomy_levels.evaluate_runtime_job("ENGINEERING_ACCEPTANCE")["allowed"]
    assert not autonomy_levels.evaluate_runtime_job("SOURCE_WRITE")["allowed"]
    assert "ENGINEERING_ACCEPTANCE" in organism_worker.HANDLERS


def test_worker_acceptance_has_no_automatic_green(monkeypatch):
    monkeypatch.setenv("OAP_LOCAL_MODE", "true")
    with patch("mission_control.offline_engineering_acceptance.run_local_acceptance",
               return_value={"status": "passed", "revision": "a" * 40}) as run:
        result = organism_worker._engineering_acceptance_job(_job())
    run.assert_called_once()
    assert result["acceptance"]["status"] == "passed"
    assert result["engineering_source_written"] is False
    assert result["engineering_execution_verified"] is False
    assert result["commander_independently_verified"] is False
    assert result["guardian_hrm_approved"] is False
    assert result["consequential_action"] is False


def test_worker_fails_closed_outside_local_mode(monkeypatch):
    monkeypatch.delenv("OAP_LOCAL_MODE", raising=False)
    with patch("mission_control.offline_engineering_acceptance.run_local_acceptance") as run:
        try:
            organism_worker._engineering_acceptance_job(_job())
        except PermissionError as exc:
            assert "first_party_local_mode_required" in str(exc)
        else:
            raise AssertionError("nonlocal worker accepted job")
        run.assert_not_called()


def test_worker_does_not_retry_or_run_forged_source(monkeypatch):
    monkeypatch.setenv("OAP_LOCAL_MODE", "true")
    forged = _job(source="chat_unapproved")
    with patch("mission_control.offline_engineering_acceptance.run_local_acceptance") as run:
        try:
            organism_worker._engineering_acceptance_job(forged)
        except PermissionError as exc:
            assert "unauthorised_engineering_job_source" in str(exc)
        else:
            raise AssertionError("forged engineering job accepted")
        retry = organism_runtime.RuntimeJob(
            job_id=forged.job_id, job_type=forged.job_type,
            payload=_job().payload, attempts=2, max_attempts=2,
            idempotency_key="bad-retry",
        )
        try:
            organism_worker._engineering_acceptance_job(retry)
        except PermissionError as exc:
            assert "engineering_test_retry_forbidden" in str(exc)
        else:
            raise AssertionError("repeated engineering tests accepted")
        run.assert_not_called()


def test_organiser_native_dispatch_requires_csrf(monkeypatch):
    monkeypatch.setattr(
        web_security, "current_authenticated_user",
        lambda: {"id": "11111111-1111-4111-8111-111111111111",
                 "name": "Founder", "email": "founder@example.test"},
    )
    monkeypatch.setattr(web_security, "private_authority_allowed", lambda user: True)
    with patch("mission_control.engineering_dispatch.queue_offline_acceptance") as enqueue:
        response = app_module.app.test_client().post(
            "/mission/organiser/engineering/acceptance",
            data={"tests": "tests/test_engineering_dispatch.py"},
        )
    assert response.status_code == 403
    enqueue.assert_not_called()


def test_organiser_native_dispatch_preserves_owner_and_queue(monkeypatch):
    monkeypatch.setattr(
        web_security, "current_authenticated_user",
        lambda: {"id": "11111111-1111-4111-8111-111111111111",
                 "name": "Founder", "email": "founder@example.test"},
    )
    monkeypatch.setattr(web_security, "private_authority_allowed", lambda user: True)
    client = app_module.app.test_client()
    with client.session_transaction() as session:
        session[web_security.CSRF_SESSION_KEY] = "b" * 48
    with patch("mission_control.engineering_dispatch.queue_offline_acceptance",
               return_value="22222222-2222-4222-8222-222222222222") as enqueue:
        response = client.post(
            "/mission/organiser/engineering/acceptance",
            data={"csrf_token": "b" * 48,
                  "tests": "tests/test_engineering_dispatch.py",
                  "authorise_tests": "on"},
        )
    assert response.status_code == 302
    assert "engineering_job=" in response.headers["Location"]
    enqueue.assert_called_once_with(
        identity_id="11111111-1111-4111-8111-111111111111",
        test_spec="tests/test_engineering_dispatch.py",
    )
