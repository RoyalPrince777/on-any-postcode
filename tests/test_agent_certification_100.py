"""Fail-closed regression checks for SMI's existing War Room passport audit."""

from mission_control import agent_passport_audit


def test_four_original_candidates_are_not_invented_or_self_certified():
    result = agent_passport_audit.passport_audit()["certification_100"]
    assert result["qualification_threshold_percent"] == 98
    assert result["readiness_target_percent"] == 100
    assert result["status"] == "locked_pending_evidence"
    assert result["read_only"] is True
    assert result["independent_commander_verified"] is False
    assert result["eligible_for_founder_final"] is False
    assert result["human_authority_final"] is True

    candidates = result["candidates"]
    assert tuple(item["name"] for item in candidates) == (
        "Gorilla", "Shark", "Twinz", "Agent Smith"
    )
    for item in candidates:
        assert item["passport_review_status"] == "passport_review"
        assert item["qualified_98"] is False
        assert item["certified_100"] is False
        assert item["qualification_percent"] is None
        assert item["readiness_percent"] is None
        assert item["missing_evidence"]
        if not item["registered_passport_found"]:
            assert item["passport_id"] is None


def test_registry_entry_alone_does_not_claim_certification(monkeypatch):
    # Replace only the registry entry in this isolated test; leave real passports intact.
    registry = agent_passport_audit.agents.AGENT_REGISTRY
    original = next(agent for agent in registry if agent["name"] == "Gorilla")
    monkeypatch.setattr(
        agent_passport_audit.agents,
        "AGENT_REGISTRY",
        tuple(agent for agent in registry if agent["name"] != "Gorilla")
        + ({"name": "Gorilla", "agent_id": "TEST-ONLY-001"},),
    )
    result = agent_passport_audit._certification_100()
    gorilla = result["candidates"][0]
    assert gorilla["registered_passport_found"] is True
    assert gorilla["passport_id"] == "TEST-ONLY-001"
    assert original["agent_id"] != "TEST-ONLY-001"
    assert gorilla["qualified_98"] is False
    assert gorilla["certified_100"] is False
    assert gorilla["qualification_percent"] is None
    assert result["eligible_for_founder_final"] is False


def test_duplicate_candidate_ids_fail_closed(monkeypatch):
    registry = agent_passport_audit.agents.AGENT_REGISTRY
    monkeypatch.setattr(
        agent_passport_audit.agents,
        "AGENT_REGISTRY",
        (
            *registry,
            {"name": "Shark", "agent_id": "TEST-ONLY-001"},
            {"name": "Shark", "agent_id": "TEST-ONLY-002"},
        ),
    )
    shark = agent_passport_audit._certification_100()["candidates"][1]
    assert shark["registered_passport_found"] is False
    assert shark["passport_id"] is None
    assert shark["certified_100"] is False


def test_all_existing_passports_are_reviewed_without_claiming_readiness():
    result = agent_passport_audit._certification_100()
    rows = result["registered_review"]
    assert len(rows) == len(agent_passport_audit.agents.AGENT_REGISTRY)
    assert result["registered_review_count"] == len(rows)
    assert all(row["qualification_percent"] is None for row in rows)
    assert all(row["certified_100"] is False for row in rows)


def test_cross_name_duplicate_passport_id_is_detected(monkeypatch):
    monkeypatch.setattr(agent_passport_audit.agents, "AGENT_REGISTRY", (
        {"name": "Test A", "agent_id": "TEST-001"},
        {"name": "Test B", "agent_id": "test-001"},
    ))
    rows = agent_passport_audit._certification_100()["registered_review"]
    assert len(rows) == 2
    assert all(row["identity_unique"] is False for row in rows)
