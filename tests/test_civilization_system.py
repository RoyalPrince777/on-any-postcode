from __future__ import annotations

from mission_control import civilization


def test_living_digital_civilization_registry_is_coherent():
    result = civilization.validate_civilization_system()
    assert result["passed"] is True
    assert result["errors"] == []
    assert result["checks"]["one_brain"] is True
    assert result["checks"]["human_authority_final"] is True
    assert result["checks"]["no_fake_green"] is True


def test_civilization_status_keeps_architecture_separate_from_live_green():
    status = civilization.get_civilization_status()
    assert status["name"] == "OAP Living Digital Civilization System"
    assert status["status"] == "architecture_protocol_defined"
    assert status["operational_green"] is False
    assert status["governance"]["proof_before_green"] is True
    assert status["governance"]["human_approval_before_consequential_action"] is True


def test_protocol_and_supplier_boundary_are_locked():
    assert civilization.LIVING_LOOP == (
        "SENSE",
        "VERIFY",
        "UNDERSTAND",
        "COORDINATE",
        "AUTHORIZE",
        "ACT",
        "OBSERVE",
        "LEARN",
        "RECOVER",
    )
    assert tuple(g["percent"] for g in civilization.PROTOCOL_GATES) == (
        "25",
        "50",
        "75",
        "100",
    )
    assert "canonical_identity" in civilization.FIRST_PARTY_AUTHORITY
    assert "compute_hosting" in civilization.REPLACEABLE_SUPPLIERS


def test_civilization_route_is_private_and_truth_labelled(client):
    response = client.get("/mission/civilization")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["operational_green"] is False
    assert payload["validation"]["passed"] is True


def test_community_capabilities_preserve_authority_and_unique_owners():
    from mission_control import civilization
    status = civilization.community_intelligence_status()
    capabilities = status["capabilities"]
    assert len(capabilities) == len({item["id"] for item in capabilities}) == 49
    owners = {item["id"]: item["owner"] for item in civilization.CIVILIZATION_DOMAINS}
    assert all(item["owner"] == owners[item["domain"]] for item in capabilities)
    assert all(item["runtime_verified"] is False for item in capabilities)
    assert status["execution_granted"] is False
    assert status["operational_green"] is False
    assert status["commander_required"] is True
    assert status["guardian_required"] is True
    assert status["hrm_evidence_required"] is True


def test_community_domain_context_never_proves_capability_execution():
    from mission_control import civilization_ecosystem_bridge, ecosystem_intelligence
    result = civilization_ecosystem_bridge.project([{
        "domain": "people", "truth_state": next(iter(ecosystem_intelligence.TRUTH_STATES)),
        "source": "test-source", "evidence": "test-reference",
    }])
    capabilities = result["community_intelligence"]["capabilities"]
    assert any(item["domain_context_count"] > 0 for item in capabilities)
    assert all(item["context_is_capability_proof"] is False for item in capabilities)
    assert all(item["runtime_verified"] is False for item in capabilities)
    assert result["execution_granted"] is False
