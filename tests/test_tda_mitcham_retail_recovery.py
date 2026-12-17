"""Fail-closed contract for the recovered Mitcham retail inventory."""
from mission_control.tda_mitcham_retail_recovery import (
    RETAIL_BUILDINGS,
    validate_retail_catalogue,
)


def test_mitcham_recovered_shops_have_unique_source_ids():
    assert validate_retail_catalogue() == 3
    assert {item["name"] for item in RETAIL_BUILDINGS} == {"Lidl", "Asda", "Hoo Hing"}

def test_mitcham_entrances_are_not_misrepresented_as_accepted():
    assert all(item["entrance_status"] in {
        "blocked_geometry", "candidate_requires_runtime_collision_test"
    } for item in RETAIL_BUILDINGS)
    assert not any(item["entrance_status"] == "verified" for item in RETAIL_BUILDINGS)
