from __future__ import annotations

from pathlib import Path

from mission_control import smi_recursive_improvement


def _smi_cycle(*, improvement_ready: bool = False):
    return {
        "gates_green": 20,
        "gates_total": 21,
        "proposal": {"evidence": ("degraded:conversation_memory",)},
        "controlled_self_improvement_runtime": {"ready": improvement_ready},
        "consequential_action": False,
    }


def _core_cycle(*, worker_fresh: bool = False):
    return {
        "observation": {"runtime_worker_fresh": worker_fresh},
        "coherence": {"issues": ("runtime_worker_not_fresh",)},
        "consequential_action": False,
    }


def _organism_cycle():
    return {
        "coherence": {"issues": ("routing_not_production_ready",)},
        "consequential_action": False,
    }


def _completion():
    return {
        "runtime_evidence": {"store_reachable": True},
        "missing_proof_gates": (
            {"id": "hrm_receipt_chain", "proven": False},
        ),
        "consequential_action": False,
    }


def test_recursive_cycle_prepares_deterministic_reversible_candidate(monkeypatch):
    monkeypatch.setenv("RENDER_GIT_COMMIT", "a" * 40)
    monkeypatch.setattr(smi_recursive_improvement.smi_runtime_autonomy, "run_cycle", _smi_cycle)
    monkeypatch.setattr(smi_recursive_improvement.oap_core_autonomy, "run_cycle", _core_cycle)
    monkeypatch.setattr(smi_recursive_improvement.organism_autonomy, "run_cycle", _organism_cycle)
    monkeypatch.setattr(
        smi_recursive_improvement.smi_completion_contract,
        "completion_status",
        _completion,
    )

    first = smi_recursive_improvement.run_cycle()
    second = smi_recursive_improvement.run_cycle()

    assert first["kind"] == "smi_governed_recursive_improvement_cycle"
    assert first["output_state"] == "REVIEW_REQUIRED"
    assert first["light"] == "orange"
    assert first["candidate"]["candidate_id"] == second["candidate"]["candidate_id"]
    assert first["candidate"]["reversible"] is True
    assert first["candidate"]["sandbox_passed"] is False
    assert first["candidate"]["promotion_ready"] is False
    assert first["proof"]["signed_approval_recorded"] is False
    assert first["proof"]["promotion_executed"] is False
    assert first["proof"]["hrm_record_created_by_this_view"] is False
    assert first["independent_approval"] is False
    assert first["independent_execution"] is False
    assert first["independent_apply"] is False
    assert first["consequential_action"] is False
    assert "self_deploy" in first["hard_locks"]


def test_recursive_cycle_fails_closed_when_an_evidence_layer_errors(monkeypatch):
    def unavailable():
        raise RuntimeError("secret detail must not escape")

    monkeypatch.setattr(smi_recursive_improvement.smi_runtime_autonomy, "run_cycle", unavailable)
    monkeypatch.setattr(smi_recursive_improvement.oap_core_autonomy, "run_cycle", _core_cycle)
    monkeypatch.setattr(smi_recursive_improvement.organism_autonomy, "run_cycle", _organism_cycle)
    monkeypatch.setattr(
        smi_recursive_improvement.smi_completion_contract,
        "completion_status",
        _completion,
    )

    cycle = smi_recursive_improvement.run_cycle()

    assert "unknown:smi_evidence" in cycle["weaknesses"]
    assert cycle["output_state"] == "REVIEW_REQUIRED"
    assert "secret detail" not in str(cycle)


def test_recursive_improvement_routes_render_live_evidence_and_no_store(
    client, monkeypatch
):
    cycle = {
        "light": "orange",
        "output_state": "REVIEW_REQUIRED",
        "recommendation": "Review evidence.",
        "weaknesses": ("proof_required:hrm_receipt_chain",),
        "proof": {
            "smi_gates_green": 20,
            "smi_gates_total": 21,
            "continuous_cycle_proven": False,
            "production_store_reachable": True,
            "governance_evidence_ready": False,
        },
        "candidate": {
            "candidate_id": "rsi-test",
            "baseline_version": "test",
            "evidence_digest": "a" * 64,
        },
        "loop": smi_recursive_improvement.LOOP_STAGES,
        "hard_locks": smi_recursive_improvement.HARD_LOCKS,
    }
    monkeypatch.setattr(smi_recursive_improvement, "run_cycle", lambda: cycle)

    page = client.get("/mission/improvement")
    api = client.get("/mission/improvement/status")
    assert page.status_code == 200
    assert "Improvement Loop" in page.get_data(as_text=True)
    assert "21-second recovery cadence" in page.get_data(as_text=True)
    assert page.headers["Cache-Control"] == "no-store"
    assert api.status_code == 200
    assert api.get_json()["output_state"] == "REVIEW_REQUIRED"
    assert api.headers["Cache-Control"] == "no-store"


def test_recursive_improvement_routes_fail_closed_anonymously(anonymous_client):
    anonymous_page = anonymous_client.get("/mission/improvement")
    anonymous_api = anonymous_client.get("/mission/improvement/status")

    assert anonymous_page.status_code == 302
    assert "/enter-my-world?next=" in anonymous_page.headers["Location"]
    assert anonymous_api.status_code == 401
    assert anonymous_api.get_json()["error"]["code"] == "authentication_required"


def test_personal_smi_and_mission_control_link_the_improvement_loop():
    mission = Path("mission_control/templates/mission.html").read_text(encoding="utf-8")
    chat = Path("mission_control/templates/ollama_chat.html").read_text(encoding="utf-8")
    controller = Path("mission_control/static/smi_chat_final.js").read_text(encoding="utf-8")

    assert "mission_control.smi_recursive_improvement_dashboard" in mission
    assert "Improvement Loop" in mission
    assert "improvementUrl" in chat
    assert "Improvement Loop" in controller


def test_heartbeat_and_single_receipt_do_not_certify_continuous_cycle(monkeypatch):
    monkeypatch.setattr(smi_recursive_improvement.smi_runtime_autonomy, "run_cycle",
                        lambda: {"controlled_self_improvement_runtime": {"ready": True}})
    monkeypatch.setattr(smi_recursive_improvement.organism_autonomy, "run_cycle", dict)
    monkeypatch.setattr(smi_recursive_improvement.smi_completion_contract, "completion_status", dict)
    monkeypatch.setattr(smi_recursive_improvement.organism_runtime, "revision_recovery_evidence",
                        lambda revision: {"observed_cadence": True, "sample_count": 7})
    for receipt_verified in (False, True):
        monkeypatch.setattr(smi_recursive_improvement.oap_core_autonomy, "run_cycle", lambda receipt_verified=receipt_verified: {
            "observation": {"runtime_worker_fresh": True, "runtime_ready": receipt_verified,
                            "runtime_job_receipt_verified": receipt_verified},
        })
        cycle = smi_recursive_improvement.run_cycle()
        assert cycle["proof"]["bounded_job_receipt_verified"] is receipt_verified
        assert cycle["proof"]["recovery_checkpoint"]["observed_cadence"] is True
        assert cycle["proof"]["continuous_cycle_proven"] is False
        assert cycle["output_state"] == "REVIEW_REQUIRED"
        assert cycle["light"] == "orange"


def test_agent_review_inventory_uses_canonical_passports_without_performance_claims():
    review = smi_recursive_improvement.agent_review_inventory()
    assert review["available"] is True
    assert review["agent_count"] == smi_recursive_improvement.agents.LOCKED_AGENT_COUNT
    assert len({row["agent_id"] for row in review["agents"]}) == review["agent_count"]
    assert any(row["agent_id"] == "NIRMATA-001" for row in review["agents"])
    assert all(row["runtime_evidence_status"] == "UNKNOWN" for row in review["agents"])
    assert all(row["performance_verified"] is False for row in review["agents"])
    assert review["upgrades_applied"] is False


def test_agent_review_inventory_fails_closed_on_invalid_registry(monkeypatch):
    monkeypatch.setattr(smi_recursive_improvement.agents, "validate_agent_registry",
                        lambda **kwargs: {"registry_complete": False})
    review = smi_recursive_improvement.agent_review_inventory()
    assert review["available"] is False
    assert review["agent_count"] is None
    assert review["agents"] == []
    assert review["upgrades_applied"] is False


def test_human_intelligence_review_applies_to_every_canonical_agent():
    review = smi_recursive_improvement.agent_review_inventory()
    assert review["available"] is True
    criteria = review["human_intelligence_criteria"]
    assert len(criteria) == len({item["id"] for item in criteria}) == 14
    assert all(item["score"] is None and item["status"] == "UNKNOWN" for item in criteria)
    assert all(row["human_intelligence_review"] == criteria for row in review["agents"])
    assert all(row["performance_verified"] is False for row in review["agents"])
    assert review["upgrades_applied"] is False


def test_mandatory_recovery_standing_review_never_certifies_source_as_runtime():
    review = smi_recursive_improvement.mandatory_recovery_review()
    assert review["commander"] == "SMI Commander"
    assert review["standing_review"] is True
    assert review["my_world_first"] is True
    assert len({row["id"] for row in review["priorities"]}) == 7
    assert all(row["runtime_status"] == "UNKNOWN" for row in review["priorities"])
    assert not any(row["repair_verified"] for row in review["priorities"])
    assert review["publication_authorized"] is False
    assert review["automatic_apply"] is False
    assert review["native_execution_verified"] is False


def test_dynamic_anatomy_alignment_preserves_existing_organs_and_truth():
    from mission_control import organism

    alignment = organism.dynamic_anatomy_alignment()
    assert alignment["nexus"]["system_id"] == "nexus"
    assert alignment["nexus"]["placement"] == "Neck and nervous bridge"
    assert alignment["living_kernel"]["system_id"] == "living_kernel"
    assert alignment["oasis"]["system_id"] == "oasis"
    assert len(alignment["nexus"]["internal_perspectives"]) == 3
    assert alignment["nexus"]["internal_perspectives"][2]["passport"] is None
    assert alignment["nexus"]["new_agents_created"] is False
    assert alignment["runtime_verified"] is False
    assert alignment["human_authority_final"] is True
    assert alignment["worldstream"]["mapping_status"] == "PROPOSED_TARGETS_REQUIRE_VERIFICATION"
    assert alignment["living_pulse"]["mapping_status"] == "PROPOSED_TARGETS_REQUIRE_VERIFICATION"
    assert organism.master_anatomy_review()["dynamic_anatomy_alignment"] == alignment


def test_recovery_review_prioritises_observed_faults_without_certifying_proof():
    recovery = {"priorities": (
        {"id": "runtime", "priority": "Native proof", "finding": "INDEPENDENT_TARGET_RECEIPTS_REQUIRED", "source_paths": ()},
        {"id": "privacy", "priority": "Private directory", "finding": "DIRECTORY_EXPOSED_IN_PUBLIC_TEMPLATE", "source_paths": ("templates/home.html",)},
    )}
    targets = smi_recursive_improvement.recovery_review_targets(recovery)
    assert [target["id"] for target in targets] == ["privacy", "runtime"]
    assert [target["kind"] for target in targets] == ["SOURCE_REPAIR_REVIEW", "PROOF_REQUIRED"]
    assert all(target["verified"] is False for target in targets)
    assert all(target["challenge"] == "Shere Khan" and target["preserve"] == "Bagheera" for target in targets)


def test_shared_recovery_snapshot_has_stable_digest_and_unique_targets():
    first = smi_recursive_improvement.recovery_intelligence_snapshot()
    second = smi_recursive_improvement.recovery_intelligence_snapshot()
    assert first["recovery_findings_digest"] == second["recovery_findings_digest"]
    targets = first["recovery_review_targets"]
    assert len(targets) == len({item["id"] for item in targets}) == 7
    assert first["mandatory_recovery"]["native_execution_verified"] is False
    assert all(item["verified"] is False for item in targets)
