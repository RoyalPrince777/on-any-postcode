"""Recovered Mitcham retail evidence from Founder Redmi TDA source archive.

This catalogue contains only named OSM building records from the playable
mitcham-map.js. Entrances are candidates, NOT accepted navigable portals.
The original game assets remain device-local and are never overwritten.
"""
RETAIL_SOURCE = ".oap/tda/mitcham-map.js"
RETAIL_BUILDINGS = (
    {"id": "95689883", "name": "Lidl", "shop": "supermarket", "facade": (-109.61, 224.50), "footway_distance_m": 10.69, "entrance_status": "blocked_geometry"},
    {"id": "95894491", "name": "Asda", "shop": "supermarket", "facade": (-295.25, 382.64), "footway_distance_m": 3.30, "entrance_status": "candidate_requires_runtime_collision_test"},
    {"id": "95894493", "name": "Hoo Hing", "shop": "supermarket", "facade": (-260.46, 479.24), "footway_distance_m": 5.26, "entrance_status": "candidate_requires_runtime_collision_test"},
)

def validate_retail_catalogue():
    ids = [item["id"] for item in RETAIL_BUILDINGS]
    assert len(ids) == len(set(ids))
    assert all(item["name"] and item["shop"] for item in RETAIL_BUILDINGS)
    assert all(len(item["facade"]) == 2 and item["footway_distance_m"] >= 0 for item in RETAIL_BUILDINGS)
    assert all(item["entrance_status"] != "verified" for item in RETAIL_BUILDINGS)
    return len(ids)
