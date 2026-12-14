from mission_control import organism, smi_master_spec


def _existing_counts():
    return {
        "major_systems": len(organism.ORGANISM_SYSTEMS),
        "brain_regions": len(organism.SMI_REGIONS),
        "physiological_systems": len(organism.PHYSIOLOGY_SYSTEMS),
        "body_organs": len(organism.BODY_ORGANS),
        "intelligence_worlds": len(organism.INTELLIGENCE_WORLDS),
    }


def test_master_spec_extends_the_existing_single_organism():
    result = smi_master_spec.validate_master_spec(_existing_counts())

    assert result["passed"] is True
    assert result["errors"] == ()
    assert result["checks"]["brains_created"] == 0
    assert result["checks"]["engines_created"] == 0
    assert result["checks"]["milestones"] == 7
    assert result["checks"]["master_objectives"] == 49
    assert result["checks"]["protocols"] == 21
    assert result["checks"]["operating_modes"] == 5


def test_identity_expressions_are_one_identity_not_separate_brains():
    identity = smi_master_spec.CANONICAL_IDENTITY

    assert identity["id"] == "smi"
    assert identity["name"] == "Sovereign Megaverse Intelligence"
    assert len(identity["expressions"]) == 7
    assert identity["separate_brains"] is False
    assert "Founder authority" in identity["preserve"]


def test_unreconciled_and_unrecovered_work_remains_truthfully_unknown():
    validation = smi_master_spec.validate_master_spec(_existing_counts())

    assert validation["checks"]["neural_divisions_reconciled"] is False
    assert validation["checks"]["neural_pathways_reconciled"] is False
    assert validation["checks"]["original_face_recovered"] is False
    assert validation["checks"]["original_voice_recovered"] is False
    assert validation["checks"]["requirement_343_dedup_complete"] is False
    assert smi_master_spec.PERSONALITY["original_face"] == "recovery_required"
    assert smi_master_spec.PERSONALITY["original_voice"] == "recovery_required"


def test_design_registry_never_pre_certifies_acceptance():
    projection = smi_master_spec.specification(_existing_counts())

    assert projection["runtime_claim"] is False
    assert projection["validation"]["checks"]["independently_accepted"] == 0
    assert set(projection["acceptance"]) == {f"M{index}" for index in range(1, 8)}
    assert all(
        gate["status"] == "Unknown"
        and gate["independently_verified"] is False
        and gate["evidence"] == ()
        for gate in projection["acceptance"].values()
    )


def test_one_owner_per_deduplicated_capability_and_commander_is_independent():
    owners = dict(smi_master_spec.FUNCTIONAL_OWNERS)

    assert len(owners) == len(smi_master_spec.FUNCTIONAL_OWNERS)
    assert owners["Independent verification"] == "Commander"
    assert owners["Certification"] == "SMI"
    assert owners["Supreme human authority"] == "Founder Final"
    assert smi_master_spec.ALWAYS_INVOLVED["smi"]["required"] is True
    assert smi_master_spec.ALWAYS_INVOLVED["commander"]["required"] is True


def test_master_spec_is_exposed_through_existing_organism_projection():
    projection = organism.get_public_anatomy()
    master = projection["smi_master_specification"]

    assert master["id"] == smi_master_spec.SPECIFICATION_ID
    assert master["identity"]["id"] == "smi"
    assert master["validation"]["passed"] is True
    assert projection["validation"]["checks"]["master_objectives"] == 49
    assert projection["validation"]["checks"]["master_acceptance_verified"] == 0
