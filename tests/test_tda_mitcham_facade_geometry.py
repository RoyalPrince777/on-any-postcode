"""Recovery acceptance: measured retail frontages are not walkable portals yet."""
from mission_control.tda_mitcham_retail_recovery import RETAIL_BUILDINGS


def test_shop_facades_are_source_located_and_distinct():
    assert len({item["facade"] for item in RETAIL_BUILDINGS}) == len(RETAIL_BUILDINGS)
    assert all(len(item["facade"]) == 2 for item in RETAIL_BUILDINGS)

def test_unsafe_lidl_entrance_remains_blocked():
    lidl = next(item for item in RETAIL_BUILDINGS if item["name"] == "Lidl")
    assert lidl["footway_distance_m"] > 9
    assert lidl["entrance_status"] == "blocked_geometry"

def test_other_entrances_still_require_real_collision_acceptance():
    for shop in RETAIL_BUILDINGS:
        if shop["name"] != "Lidl":
            assert shop["entrance_status"] == "candidate_requires_runtime_collision_test"
