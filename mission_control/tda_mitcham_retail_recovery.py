"""Recovered Mitcham retail evidence from Founder Redmi TDA source archive.

This catalogue contains only named OSM building records from the playable
mitcham-map.js. Entrances are candidates, NOT accepted navigable portals.
The original game assets remain device-local and are never overwritten.
"""
RETAIL_SOURCE = ".oap/tda/mitcham-map.js"
RETAIL_BUILDINGS = (
    {"id": "95689883", "name": "Lidl", "shop": "supermarket", "entrance_status": "blocked_geometry"},
    {"id": "95894491", "name": "Asda", "shop": "supermarket", "entrance_status": "candidate_requires_runtime_collision_test"},
    {"id": "95894493", "name": "Hoo Hing", "shop": "supermarket", "entrance_status": "candidate_requires_runtime_collision_test"},
)

def validate_retail_catalogue():
    ids = [item["id"] for item in RETAIL_BUILDINGS]
    assert len(ids) == len(set(ids))
    assert all(item["name"] and item["shop"] for item in RETAIL_BUILDINGS)
    assert all(item["entrance_status"] != "verified" for item in RETAIL_BUILDINGS)
    return len(ids)
