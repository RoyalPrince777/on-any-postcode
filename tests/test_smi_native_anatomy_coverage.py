from mission_control import organism_autonomy
from mission_control.organism import ORGANISM_SYSTEMS


def test_native_anatomy_coverage_does_not_inherit_execution():
    result = organism_autonomy.native_anatomy_evidence(
        {"observation": {"oap_core_autonomy_ready": True}},
        {"health_checks": {"nexus": True, "identity": True, "permission": False}},
    )
    coverage = result["observation_coverage"]
    assert coverage["canonical_systems"] == len(ORGANISM_SYSTEMS)
    assert coverage["mapped_systems"] == sum(
        bool(item["checks"]) for item in result["systems"].values()
    )
    assert coverage["observed_systems"] == 2
    assert coverage["independently_verified_systems"] == 0
    assert result["systems"]["identity"]["observed"] is False
    assert result["full_organism_verified"] is False


def test_native_anatomy_missing_checks_remain_unverified():
    result = organism_autonomy.native_anatomy_evidence({}, {})
    assert result["observation_coverage"]["observed_systems"] == 0
    assert result["unverified_operational_status"] == "Unknown"
