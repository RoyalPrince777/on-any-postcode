"""Native offline path must expose capability evidence without fake Green."""

from mission_control import oap_inference_gateway, offline_native_capabilities


def _local_gate(monkeypatch, *, allowed=False):
    monkeypatch.setattr(
        offline_native_capabilities.engineering_dispatch,
        "offline_acceptance_capability",
        lambda: {
            "request_allowed": allowed,
            "reason": "canonical checkout inspected",
            "worker_verified": False,
        },
    )


def test_offline_route_avoids_local_probes_when_disabled(monkeypatch):
    monkeypatch.setenv("OAP_LOCAL_MODE", "false")
    monkeypatch.setattr(oap_inference_gateway, "OFFLINE_ONLY", False)
    monkeypatch.setattr(
        oap_inference_gateway, "probe_local",
        lambda: (_ for _ in ()).throw(AssertionError("probe must not run")),
    )
    _local_gate(monkeypatch)
    state = offline_native_capabilities.status()
    assert state["inference_status"] == "Unknown"
    assert state["local_model_listed"] is False
    assert state["native_test_requestable"] is False
    assert state["fully_offline_verified"] is False
    assert state["public_release_approved"] is False


def test_local_model_inventory_is_not_native_execution_proof(monkeypatch):
    monkeypatch.setenv("OAP_LOCAL_MODE", "true")
    monkeypatch.setattr(oap_inference_gateway, "OFFLINE_ONLY", True)
    monkeypatch.setattr(oap_inference_gateway, "LOCAL_ENABLED", True)
    monkeypatch.setattr(oap_inference_gateway, "_local_endpoint_allowed", lambda: True)
    monkeypatch.setattr(
        oap_inference_gateway, "probe_local",
        lambda: {"reachable": True, "model_available": True},
    )
    _local_gate(monkeypatch, allowed=True)
    state = offline_native_capabilities.status()
    assert state["inference_status"] == "Incomplete"
    assert state["local_model_listed"] is True
    assert state["native_test_requestable"] is True
    assert state["native_worker_verified"] is False
    assert state["offline_founder_login_verified"] is False
    assert state["offline_hrm_storage_verified"] is False
    assert state["android_native_verified"] is False
    assert state["fully_offline_verified"] is False


def test_offline_route_rejects_nonloopback_model_probes(monkeypatch):
    monkeypatch.setenv("OAP_LOCAL_MODE", "true")
    monkeypatch.setattr(oap_inference_gateway, "OFFLINE_ONLY", True)
    monkeypatch.setattr(oap_inference_gateway, "LOCAL_ENABLED", True)
    monkeypatch.setattr(oap_inference_gateway, "_local_endpoint_allowed", lambda: False)
    monkeypatch.setattr(
        oap_inference_gateway, "probe_local",
        lambda: (_ for _ in ()).throw(AssertionError("nonloopback probe")),
    )
    _local_gate(monkeypatch)
    assert offline_native_capabilities.status()["inference_status"] == "Unknown"


def test_unavailable_local_probe_fails_closed(monkeypatch):
    monkeypatch.setenv("OAP_LOCAL_MODE", "true")
    monkeypatch.setattr(oap_inference_gateway, "OFFLINE_ONLY", True)
    monkeypatch.setattr(oap_inference_gateway, "LOCAL_ENABLED", True)
    monkeypatch.setattr(oap_inference_gateway, "_local_endpoint_allowed", lambda: True)
    monkeypatch.setattr(
        oap_inference_gateway, "probe_local",
        lambda: (_ for _ in ()).throw(ConnectionError("disconnected")),
    )
    _local_gate(monkeypatch)
    assert offline_native_capabilities.status()["fully_offline_verified"] is False
    assert offline_native_capabilities.status()["local_model_listed"] is False
