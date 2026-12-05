"""Founder UI contract for the SMI Archive organiser surface."""
import app as app_module
from mission_control import (
    connectivity_briefs,
    organiser_schedules,
    public_store,
    smi_chat_runtime_core,
    web_security,
)


def _client(monkeypatch, *, founder=True):
    monkeypatch.setattr(
        web_security,
        "current_authenticated_user",
        lambda: {
            "id": "11111111-1111-4111-8111-111111111111",
            "name": "Founder", "email": "founder@example.test",
        },
    )
    monkeypatch.setattr(web_security, "private_authority_allowed", lambda user: founder)
    monkeypatch.setattr(public_store, "ensure_authenticated_user", lambda *a, **k: None)
    monkeypatch.setattr(organiser_schedules, "list_all", lambda owner: ())
    monkeypatch.setattr(connectivity_briefs, "list_all", lambda owner: ())
    monkeypatch.setattr(smi_chat_runtime_core, "list_conversations", lambda owner: [])
    return app_module.app.test_client()


def test_organiser_dashboard_is_founder_only_and_truthful(monkeypatch):
    blocked = _client(monkeypatch, founder=False)
    assert blocked.get("/mission/organiser").status_code == 403

    client = _client(monkeypatch)
    response = client.get("/mission/organiser")
    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert "SMI Archive" in page
    assert "History" in page
    assert "Synthetic Mind Intelligence" in page
    assert "Sovereign Megaverse Intelligence" in page
    assert "Synthetic Machine Intelligence" in page
    assert "The Claw Test" in page
    assert "What can break this?" in page
    assert "No owner-scoped schedule receipt has reached SMI yet" in page
    assert "No reviewed briefing receipt exists inside OAP" in page
    assert "Automation authority" in page
    assert "None" in page


def test_connectivity_brief_import_requires_csrf(monkeypatch):
    client = _client(monkeypatch)
    response = client.post("/mission/organiser/connectivity-briefs", data={})
    assert response.status_code == 403
    assert "csrf_failed" in response.get_data(as_text=True)


def test_connectivity_brief_import_is_audited_draft_not_approval(monkeypatch):
    client = _client(monkeypatch)
    captured = {}

    def save(owner, brief, **kwargs):
        captured["owner"] = owner
        captured["brief"] = brief
        return {"changed": True, "brief_id": brief.brief_id}

    monkeypatch.setattr(connectivity_briefs, "upsert", save)
    with client.session_transaction() as session:
        session[web_security.CSRF_SESSION_KEY] = "a" * 48
    response = client.post(
        "/mission/organiser/connectivity-briefs",
        data={
            "csrf_token": "a" * 48,
            "source_run_id": "a" * 32,
            "title": "SMI 6G + ISAC Brief",
            "completed_at": "2026-10-02T08:00:00+01:00",
            "summary": "Measured evidence only; no production-radio claim.",
            "evidence_links": "https://www.itu.int/imt-2030",
            "evidence_score": "72",
            "decision": "watch",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.headers["Location"].startswith("/mission/organiser?imported=")
    brief = captured["brief"]
    assert brief.source == "chatgpt_automation"
    assert brief.decision == "watch"
    assert brief.evidence_links == ("https://www.itu.int/imt-2030",)


def test_organiser_projects_owner_conversations_without_execution_claim(monkeypatch):
    client = _client(monkeypatch)

    def history(owner):
        assert owner == "11111111-1111-4111-8111-111111111111"
        return [{"conversation_id": "example", "title": "Circle session",
                 "updated_at": "2026-11-30", "message_count": 3, "preview": "private body"}]

    monkeypatch.setattr(smi_chat_runtime_core, "list_conversations", history)
    page = client.get("/mission/organiser").get_data(as_text=True)
    assert "Circle session" in page
    assert "3 messages" in page
    assert "private body" not in page
    assert "does not establish independent agent execution" in page


def test_organiser_conversation_store_failure_is_unknown(monkeypatch):
    client = _client(monkeypatch)

    def unavailable(owner):
        raise RuntimeError("private database detail")

    monkeypatch.setattr(smi_chat_runtime_core, "list_conversations", unavailable)
    page = client.get("/mission/organiser").get_data(as_text=True)
    assert "Conversation store unavailable. Archive coverage unknown." in page
    assert "private database detail" not in page


def test_engineering_acceptance_requires_csrf_and_explicit_founder_action(monkeypatch):
    from mission_control import engineering_dispatch

    client = _client(monkeypatch)
    queued = []
    monkeypatch.setattr(engineering_dispatch, "queue_offline_acceptance",
                        lambda **kwargs: queued.append(kwargs) or "22222222-2222-4222-8222-222222222222")
    url = "/mission/organiser/engineering/acceptance"
    without_csrf = client.post(url, data={"tests": "tests/test_engineering_dispatch.py"})
    assert without_csrf.status_code == 403
    with client.session_transaction() as session:
        session[web_security.CSRF_SESSION_KEY] = "a" * 48
    without_authorisation = client.post(url, data={
        "csrf_token": "a" * 48, "tests": "tests/test_engineering_dispatch.py",
    })
    assert without_authorisation.status_code == 403
    assert queued == []

    accepted = client.post(url, data={
        "csrf_token": "a" * 48, "tests": "tests/test_engineering_dispatch.py",
        "authorise_tests": "on",
    }, follow_redirects=False)
    assert accepted.status_code == 302
    assert "engineering_job=" in accepted.headers["Location"]
    assert queued == [{"identity_id": "11111111-1111-4111-8111-111111111111",
                       "test_spec": "tests/test_engineering_dispatch.py"}]


def test_engineering_acceptance_founder_only(monkeypatch):
    client = _client(monkeypatch, founder=False)
    assert client.post("/mission/organiser/engineering/acceptance", data={}).status_code == 403


def test_organiser_exposes_21_native_truth_gates_without_fake_green(monkeypatch):
    client = _client(monkeypatch)
    response = client.get("/mission/organiser#native-truth-21")
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert 'id="native-truth-21"' in page
    assert page.count('data-native-check="') == 21
    assert 'data-native-check="mind.evidence"' in page
    assert 'data-native-check="body.execution"' in page
    assert 'data-native-check="soul.guardian_safety"' in page
    assert "Verified: 0 / 21" in page
    assert "Unknown: 21" in page
    assert "not 21 proven independent worker processes" in page
    assert response.headers["Cache-Control"] == "no-store"


def test_organiser_shows_latest_owned_native_failure_without_false_21_green(monkeypatch):
    from mission_control import engineering_dispatch

    client = _client(monkeypatch)
    seen = []
    def latest(*, identity_id):
        seen.append(identity_id)
        return {
            "job_id": "22222222-2222-4222-8222-222222222222",
            "queue_state": "DEAD_LETTER",
            "test_status": "Failed",
            "error_code": "engineeringgateerror",
            "revision": "a" * 40,
            "independent_verification": False,
        }
    monkeypatch.setattr(engineering_dispatch, "latest_offline_acceptance_status", latest)
    page = client.get("/mission/organiser").get_data(as_text=True)
    assert seen == ["11111111-1111-4111-8111-111111111111"]
    assert "Native job Truth Mode:" in page
    assert "DEAD_LETTER" in page
    assert "Failure code engineeringgateerror" in page
    assert "Verified: 0 / 21" in page
    assert "Unknown: 21" in page


def test_organiser_selected_job_does_not_fallback_to_someone_elses_latest(monkeypatch):
    from mission_control import engineering_dispatch

    client = _client(monkeypatch)
    def denied(**kwargs):
        raise PermissionError("job_not_found_for_owner")
    def no_latest(**kwargs):
        raise AssertionError("selected failed lookup must not fall back")
    monkeypatch.setattr(engineering_dispatch, "offline_acceptance_status", denied)
    monkeypatch.setattr(engineering_dispatch, "latest_offline_acceptance_status", no_latest)
    page = client.get(
        "/mission/organiser?engineering_job=22222222-2222-4222-8222-222222222222"
    ).get_data(as_text=True)
    assert "Unknown" in page
    assert "job_not_found_for_owner" not in page


def test_organiser_disables_native_execution_without_local_checkout(monkeypatch):
    monkeypatch.setenv("OAP_LOCAL_MODE", "false")
    page = _client(monkeypatch).get("/mission/organiser").get_data(as_text=True)
    assert 'data-native-acceptance-gate="locked"' in page
    assert 'disabled aria-disabled="true"' in page
    assert "Native acceptance locked" in page
    assert "Verified: 0 / 21" in page


def test_local_native_acceptance_request_control_is_not_worker_certification(monkeypatch, tmp_path):
    from mission_control import engineering_dispatch

    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(
        engineering_dispatch, "__file__",
        str(tmp_path / "mission_control" / "engineering_dispatch.py"),
    )
    monkeypatch.setenv("OAP_LOCAL_MODE", "true")
    gate = engineering_dispatch.offline_acceptance_capability()
    assert gate["request_allowed"] is True
    assert gate["worker_verified"] is False
    page = _client(monkeypatch).get("/mission/organiser").get_data(as_text=True)
    assert 'data-native-acceptance-gate="requestable"' in page
    assert "Run bounded native acceptance" in page
    assert 'disabled aria-disabled="true"' not in page
    assert "Verified: 0 / 21" in page


def test_private_organiser_shows_offline_native_truth_not_a_second_system(monkeypatch):
    from mission_control import offline_native_capabilities

    monkeypatch.setattr(
        offline_native_capabilities,
        "status",
        lambda: {
            "inference_status": "Unknown",
            "inference_detail": "No local model receipt.",
            "local_process": False,
            "offline_only_policy": False,
            "native_test_requestable": False,
            "native_test_request_reason": "Local mode unavailable.",
            "fully_offline_verified": False,
        },
    )
    assert _client(monkeypatch, founder=False).get("/mission/organiser").status_code == 403
    response = _client(monkeypatch).get("/mission/organiser")
    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert 'id="native-offline"' in page
    assert 'data-offline-native="local-inference"' in page
    assert 'data-offline-native="native-worker"' in page
    assert 'data-offline-native="private-auth"' in page
    assert 'data-offline-native="device"' in page
    assert "Local model: Unknown" in page
    assert "Native execution: Unknown" in page
    assert "Offline authentication: Unknown" in page
    assert "Android native runtime: Unknown" in page
    assert "full offline readiness" in page
    assert "Founder Final only" in page
