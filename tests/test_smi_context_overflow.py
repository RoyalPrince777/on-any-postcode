"""Backend rejection contracts, with all network calls intercepted."""
import io
import json
from collections import deque
from urllib.error import HTTPError

import pytest

from mission_control import home_node_bridge, smi_chat_runtime
from mission_control import oap_inference_gateway as gateway
from oap.contracts import ContextWindowError
from oap.smi.memory_orchestrator import reject_context_overflow
from scripts import oap_home_node_inference_worker as worker


def test_private_payload_disables_backend_truncation_and_context_shift():
    payload = gateway._payload("review", [], {}, [], code_mode=False)
    assert payload["truncate"] is False
    assert payload["shift"] is False
    assert "founder-lock:" in json.dumps(payload["messages"])
    # Context allocation is not guessed or increased on the device.
    assert "num_ctx" not in payload["options"]


@pytest.mark.parametrize("error", [
    "input length exceeds the context length (private-example)",
    "prompt is too long for the context window",
    "context shift is disabled",
])
def test_context_rejections_are_fixed_terminal_errors_without_raw_text(error):
    with pytest.raises(ContextWindowError, match="^local_context_window_exceeded$"):
        reject_context_overflow({"error": error})
    reject_context_overflow({"error": "model not found"})


@pytest.mark.parametrize("route", ["direct", "bridge"])
def test_reported_context_overflow_never_triggers_another_provider(monkeypatch, route):
    def rejected(*_args, **_kwargs):
        raise ContextWindowError("local_context_window_exceeded")

    def unavailable(*_args, **_kwargs):
        raise RuntimeError("local_inference_unavailable")

    def forbidden(*_args, **_kwargs):
        pytest.fail("Context rejection must not trigger another inference route")

    monkeypatch.setattr(gateway, "_call_local", rejected if route == "direct" else unavailable)
    monkeypatch.setattr(gateway, "_call_bridge", rejected if route == "bridge" else forbidden)
    monkeypatch.setattr(gateway, "FALLBACK_ENABLED", True)
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    with pytest.raises(ContextWindowError):
        gateway.generate(forbidden, "review", adaptive_memory=["evidence"])
    assert gateway.observed_inference_route() is None


@pytest.mark.parametrize("route", ["direct", "worker"])
def test_http_context_rejection_is_classified_before_generic_availability_failure(monkeypatch, route):
    def reject(request, **_kwargs):
        payload = json.loads(request.data)
        assert payload["truncate"] is False
        assert payload["shift"] is False
        raise HTTPError(request.full_url, 400, "Bad Request", {}, io.BytesIO(
            b'{"error":"input length exceeds context length; private-example"}'
        ))

    monkeypatch.setattr(gateway.urlrequest, "urlopen", reject)
    monkeypatch.setattr(gateway, "LOCAL_ENABLED", True)
    monkeypatch.setattr(gateway, "LOCAL_URL", "http://127.0.0.1:11434/api/chat")
    with pytest.raises(ContextWindowError, match="^local_context_window_exceeded$"):
        if route == "direct":
            gateway._call_local("review", [], {}, [], code_mode=False)
        else:
            worker._run_local(gateway._payload("review", [], {}, [], code_mode=False))


def test_bridge_preserves_terminal_worker_error_instead_of_allowing_cloud_fallback(monkeypatch):
    original_job = home_node_bridge._Job

    def rejected_job(**kwargs):
        job = original_job(**kwargs)
        job.error = "ContextWindowError"
        job.event.set()
        return job

    monkeypatch.setattr(home_node_bridge, "configured", lambda: True)
    monkeypatch.setattr(home_node_bridge, "_worker_recent_locked", lambda _now: True)
    monkeypatch.setattr(home_node_bridge, "_JOBS", {})
    monkeypatch.setattr(home_node_bridge, "_PENDING", deque())
    monkeypatch.setattr(home_node_bridge, "_Job", rejected_job)
    with pytest.raises(ContextWindowError, match="^local_context_window_exceeded$"):
        home_node_bridge.submit_inference({"messages": [{"role": "user", "content": "review"}]})


def test_context_failure_is_visible_without_a_completion_event(monkeypatch):
    def rejected(*_args, **_kwargs):
        raise ContextWindowError("local_context_window_exceeded")

    monkeypatch.setattr(smi_chat_runtime, "chat", rejected)
    events = list(smi_chat_runtime.chat_events("review", "founder", "Founder"))
    errors = [event for event in events if event.get("type") == "error"]
    assert errors[0]["code"] == "context_window_exceeded"
    assert "no cloud fallback" in errors[0]["message"]
    assert not any(event.get("type") == "complete" for event in events)
