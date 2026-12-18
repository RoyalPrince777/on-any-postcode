from __future__ import annotations

import json

from mission_control import brain, config, organism


def test_canonical_architecture_passes_all_integrity_checks():
    validation = organism.validate_architecture()

    assert validation["passed"] is True
    assert validation["errors"] == []
    assert validation["checks"]["brain_count"] == 1
    assert validation["checks"]["duplicate_systems"] == 0
    assert validation["checks"]["duplicate_names"] == 0
    assert validation["checks"]["overlapping_anatomy_roles"] == 0
    assert validation["checks"]["duplicate_agent_roles"] == 0
    assert validation["checks"]["intelligence_worlds"] == 7
    assert validation["checks"]["intelligence_families"] == 7
    assert validation["checks"]["registered_agents"] == 78
    assert validation["checks"]["locked_agent_count"] == 78
    assert validation["checks"]["missing_passports"] == 0
    assert validation["checks"]["roster_complete"] is True
    assert validation["checks"]["proposed_passports"] == 0
    assert validation["checks"]["registry_ready_for_activation"] is False
    assert validation["checks"]["final_authority"] == "Human Authority"


def test_locked_anatomy_and_governance_are_preserved():
    systems = {item["id"]: item for item in organism.ORGANISM_SYSTEMS}
    regions = {item["id"]: item for item in organism.SMI_REGIONS}

    assert systems["smi"]["anatomy"] == "Brain"
    assert systems["living_kernel"]["anatomy"] == "Heart"
    assert systems["nexus"]["anatomy"] == "Neck and nervous system"
    assert systems["living_kernel"]["aliases"] == ("OAP Kernel",)
    assert regions["brainstem"]["kind"] == "bridge"
    assert regions["synthetic_mind"]["kind"] == "internal_organ"
    assert tuple(part["name"] for part in organism.AGENT_ANATOMY) == (
        "Soul",
        "Mind",
        "Body",
    )
    assert [
        (step["actor"], step["action"]) for step in organism.GOVERNANCE_LAW
    ] == [
        ("Intelligence", "proposes"),
        ("Guardian", "protects"),
        ("Builder", "creates"),
        ("Identity", "validates"),
        ("Sovereign", "decides"),
        ("HRM", "remembers"),
        ("Organism", "grows"),
    ]
    sovereign = next(
        step for step in organism.GOVERNANCE_LAW if step["actor"] == "Sovereign"
    )
    assert sovereign["authority"] == "Human Authority"


def test_canonical_projection_excludes_prohibited_and_legacy_names():
    projection = json.dumps(organism.get_public_anatomy())

    assert "Kaa" not in projection
    assert "Council" not in projection
    assert len(organism.INTELLIGENCE_WORLDS) == 7
    assert "Matrix Intelligence" in organism.INTELLIGENCE_WORLDS
    assert "Earth Intelligence" in organism.INTELLIGENCE_WORLDS
    assert "GPT Intelligence" not in organism.INTELLIGENCE_WORLDS
    assert len(set(organism.ADVISORY_AGENTS)) == len(organism.ADVISORY_AGENTS)


def test_every_proposed_refinement_requires_human_approval():
    proposals = organism.get_public_anatomy()["proposed_refinements"]

    assert proposals
    assert all(proposal["requires_human_approval"] is True for proposal in proposals)


def test_duplicate_name_or_second_brain_is_rejected():
    duplicate = {
        **organism.ORGANISM_SYSTEMS[0],
        "id": "duplicate_oasis",
        "aliases": ("NEXUS",),
        "anatomy": "Brain",
    }
    validation = organism.validate_architecture(
        systems=(*organism.ORGANISM_SYSTEMS, duplicate)
    )

    assert validation["passed"] is False
    assert any("Duplicate system names or aliases" in error for error in validation["errors"])
    assert any("one and only brain" in error for error in validation["errors"])


def test_duplicate_agent_roles_are_rejected_before_refinement():
    validation = organism.validate_architecture(
        agent_roles=(
            {"agent": "Neo", "role": "region_advisor"},
            {"agent": "Akela", "role": "region_advisor"},
        )
    )

    assert validation["passed"] is False
    assert any("Duplicate agent roles" in error for error in validation["errors"])


def test_organism_page_is_read_only_and_does_not_create_database(
    client, tmp_path, monkeypatch
):
    database_path = tmp_path / "organism-view.db"
    monkeypatch.setattr(config, "OAP_DATABASE_PATH", str(database_path))

    response = client.get("/mission/organism")

    page = response.get_data(as_text=True)
    assert response.status_code == 200
    assert "Canonical boundaries verified" in page
    assert "Digital Organism Anatomy" in page
    assert "Human approval required" in page
    assert "SMI" in page
    assert "Soul–Mind–Body" in page
    assert "Kaa" not in page
    assert "Council" not in page
    assert not database_path.exists()
    assert client.post("/mission/organism").status_code == 405


def test_smi_cannot_emit_an_independent_execute_decision():
    assert "EXECUTE" not in organism.SMI_OUTPUT_STATES
    assert organism.APPROVED_STATE_PATH.index("HUMAN_APPROVED") < (
        organism.APPROVED_STATE_PATH.index("KERNEL_EXECUTED")
    )


def test_smi_learning_circuit_is_single_brain_bounded_and_fail_closed():
    status = brain.learning_circuit_status()

    assert status["brain_count"] == 1
    assert [step["step"] for step in status["circuit"]] == [
        "Thalamus",
        "Hippocampus",
        "Cortex",
        "Corpus callosum",
        "Cerebellum",
        "Frontal lobe",
        "Amygdala / Aegis",
        "Guardian",
        "Green Gate",
        "Human Authority",
        "HRM / JOOG",
    ]
    assert status["states"] == ("EXPERIENCE", "LEARNING", "PROVISIONAL", "CONSOLIDATED")
    assert status["state"] == "LEARNING"
    assert status["sandbox_passed"] is False
    assert status["promotion_ready"] is False
    assert status["green_gate_passed"] is False
    assert status["founder_final"] is False
    assert status["full_green"] is False
    assert status["self_promotion_allowed"] is False
    assert status["self_apply_allowed"] is False
    assert status["automatic_deploy_allowed"] is False
    assert status["human_authority_final"] is True


def test_smi_learning_circuit_only_consolidates_after_every_promotion_proof():
    provisional = brain.learning_circuit_status(
        sandbox_passed=True,
        promotion_ready=True,
    )
    assert provisional["state"] == "PROVISIONAL"
    assert provisional["full_green"] is False

    consolidated = brain.learning_circuit_status(
        sandbox_passed=True,
        promotion_ready=True,
        signed_approval_recorded=True,
        green_gate_passed=True,
        founder_final=True,
    )
    assert consolidated["state"] == "CONSOLIDATED"
    assert consolidated["full_green"] is True
    assert consolidated["self_promotion_allowed"] is False


def test_dynamic_is_nested_in_existing_read_only_organism(client):
    from mission_control import smi_auto

    response = client.get("/mission/organism")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    page = response.get_data(as_text=True)
    assert page.count('id="smi-dynamic"') == 1
    for label in ("Dynamic Lead &amp; Alliances", "Dynamic Strength",
                  "Family Intelligence", "Intelligence Routing"):
        assert label in page
    assert "No execution or approval granted." in page
    assert "Commander mandatory" not in page
    assert "Advisory selection only." in page
    assert "Operational rating: unrated." in page
    result = smi_auto.route_divisions([row[0] for row in smi_auto.DYNAMIC_DIVISIONS])
    assert len(result["divisions"]) == 7
    assert result["thinking_depth"] == 21
    assert not result["execution_granted"]
    assert not result["approval_granted"]
    assert result["mission_protocol_keeper"]["required"]
    assert client.post("/mission/organism").status_code == 405


def test_dynamic_controls_reuse_governed_route(client):
    page = client.get("/mission/organism").get_data(as_text=True)
    assert page.count('id="dynamic-selection"') == 1
    assert page.count('name="division"') == 7
    assert 'id="dynamic-thinking"' in page
    assert 'id="dynamic-mission"' in page
    assert 'name="division" value="truth" checked' not in page
    assert "Describe the task before selecting specialists." in page
    assert "Review fit" in page
    assert "Commander mandatory" not in page
    assert "family.recommended_specialists.join" not in page
    assert '/mission/war-room/divisions/route' in page
    assert 'X-OAP-CSRF' in page
    assert 'plan.execution_granted !== false' in page
    assert 'output.textContent' in page
    assert client.post("/mission/war-room/divisions/route", json={"divisions": ["engineering"]}).status_code == 403


def test_advisory_selection_uses_mission_without_echoing_founder_commands(client, monkeypatch):
    from mission_control import web_security

    monkeypatch.setattr(
        web_security, "current_authenticated_user",
        lambda: {"id": "11111111-1111-4111-8111-111111111111"},
    )
    monkeypatch.setattr(web_security, "private_authority_allowed", lambda user: True)
    csrf = "a" * 48
    with client.session_transaction() as session:
        session[web_security.CSRF_SESSION_KEY] = csrf
    secret_mission = "FOUNDER_COMMAND_NOT_FOR_WEBSITE_9876"
    private_notes = "PRIVATE_NOTES_NOT_FOR_WEBSITE_4321"
    response = client.post(
        "/mission/war-room/divisions/route",
        json={"divisions": ["engineering"], "thinking": "3",
              "mission": secret_mission, "notes": private_notes},
        headers={"X-OAP-CSRF": csrf},
    )
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    payload = response.get_json()
    assert payload["selection_only"] is True
    assert payload["execution_granted"] is False
    assert payload["approval_granted"] is False
    assert payload["mission_protocol_keeper"]["required"] is True
    assert "mission" not in payload
    assert "notes" not in payload
    assert secret_mission not in response.get_data(as_text=True)
    assert private_notes not in response.get_data(as_text=True)
