"""Read-only offline capability Truth Mode for the existing Founder Organiser.

This is NOT a new execution service, identity provider or worker. It exposes
the local inference and native acceptance gates without assuming that network
authentication, database storage, or a physical Android runtime are offline.
"""
from __future__ import annotations

import os
from typing import Any

from . import engineering_dispatch, oap_inference_gateway


def status() -> dict[str, Any]:
    """Describe only the capabilities of the current process, never a device."""
    local_mode = os.environ.get("OAP_LOCAL_MODE", "").strip().lower() in {
        "1", "true", "yes",
    }
    offline_only = oap_inference_gateway.OFFLINE_ONLY is True
    loopback = oap_inference_gateway._local_endpoint_allowed()
    acceptance = engineering_dispatch.offline_acceptance_capability()

    # The existing GET /api/tags probe is confined to local loopback. Do not
    # contact a bridge or remote model, and do not send a Founder prompt.
    probe = {"reachable": False, "model_available": False}
    if local_mode and offline_only and loopback and oap_inference_gateway.LOCAL_ENABLED:
        try:
            probe = oap_inference_gateway.probe_local()
        except Exception:  # noqa: BLE001 - unavailable model stays unverified.
            probe = {"reachable": False, "model_available": False}

    listed = (
        local_mode
        and offline_only
        and loopback
        and probe.get("reachable") is True
        and probe.get("model_available") is True
    )
    inference_state = "Incomplete" if listed else "Unknown"
    return {
        "local_process": local_mode,
        "offline_only_policy": offline_only,
        "loopback_endpoint": loopback,
        "local_model_listed": listed,
        "inference_status": inference_state,
        "inference_detail": (
            "Local model listed by loopback service; actual response and offline isolation not verified."
            if listed else
            "Local Ollama model not proven. Requires local mode, offline-only policy and a loopback model."
        ),
        "native_test_requestable": acceptance.get("request_allowed") is True,
        "native_test_request_reason": str(acceptance.get("reason") or "unknown"),
        "native_worker_verified": False,
        "offline_founder_login_verified": False,
        "offline_hrm_storage_verified": False,
        "android_native_verified": False,
        "network_egress_independently_proven": False,
        "fully_offline_verified": False,
        "public_release_approved": False,
        "independent_commander_verified": False,
        "human_authority_final": True,
    }
