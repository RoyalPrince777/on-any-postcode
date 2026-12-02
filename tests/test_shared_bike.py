from __future__ import annotations

import time

import pytest

from mission_control import shared_bike


def test_shared_bike_status_is_read_only_when_unconfigured(monkeypatch):
    monkeypatch.delenv("OAP_SHARED_BIKE_LIME_GBFS_URL", raising=False)
    monkeypatch.delenv("OAP_SHARED_BIKE_FOREST_GBFS_URL", raising=False)
    monkeypatch.delenv("OAP_SHARED_BIKE_ALLOWED_HOSTS", raising=False)

    state = shared_bike.status()
    assert state["area"] == "Mitcham / CR4"
    assert state["protocol"] == "GBFS"
    assert state["configured_operator_count"] == 0
    assert state["feed_configured"] is False
    assert state["live_feed_connected"] is False
    assert state["unlock_enabled"] is False
    assert state["lock_enabled"] is False
    assert state["payment_enabled"] is False
    assert state["motor_control_enabled"] is False


def test_mitcham_discovery_normalizes_public_gbfs_without_control(monkeypatch):
    monkeypatch.setenv("OAP_SHARED_BIKE_ALLOWED_HOSTS", "feeds.example")
    monkeypatch.setenv(
        "OAP_SHARED_BIKE_LIME_GBFS_URL",
        "https://feeds.example/london/gbfs.json",
    )
    discovery = {
        "data": {
            "feeds": [
                {
                    "name": "vehicle_status",
                    "url": "https://feeds.example/london/vehicle_status.json",
                },
                {"name": "vehicle_types", "url": "https://feeds.example/london/vehicle_types.json"}
            ]
        }
    }
    vehicles = {
        "last_updated": time.time(),
        "data": {
            "vehicles": [
                {
                    "vehicle_id": "bike-near",
                    "vehicle_type_id": "electric-bike",
                    "current_fuel_percent": 0.75,
                    "lat": 51.404,
                    "lon": -0.169,
                    "is_reserved": False,
                    "is_disabled": False,
                    "rental_uris": {
                        "android": "operator://bike-near",
                    },
                },
                {
                    "vehicle_id": "bike-far",
                    "vehicle_type_id": "electric-bike",
                    "current_fuel_percent": 0.75,
                    "lat": 51.60,
                    "lon": -0.169,
                    "is_reserved": False,
                    "is_disabled": False,
                },
            ]
        }
    }

    def fake_fetch(url: str, *, authorization: str = ""):
        assert authorization == ""
        if url.endswith("/vehicle_types.json"):
            return {"data": {"vehicle_types": [{"vehicle_type_id": "electric-bike",
                    "form_factor": "bicycle", "propulsion_type": "electric_assist"}]}}
        return discovery if url.endswith("/gbfs.json") else vehicles

    monkeypatch.setattr(shared_bike, "_fetch_json", fake_fetch)

    state = shared_bike.nearby_mitcham(radius_km=5)
    assert state["configured_operator_count"] == 1
    assert state["operators"]["lime"]["connected"] is True
    assert state["vehicle_count"] == 1
    vehicle = state["vehicles"][0]
    assert vehicle["operator"] == "lime"
    assert vehicle["battery_percent"] == 75.0
    assert vehicle["source"] == "operator_public_gbfs"
    assert vehicle["read_only"] is True
    assert vehicle["unlock_performed"] is False
    assert vehicle["lock_performed"] is False
    assert vehicle["payment_performed"] is False
    assert vehicle["motor_control_performed"] is False
    assert vehicle["oap_vehicle_id"].startswith("oap-bike-")
    assert "bike-near" not in vehicle["oap_vehicle_id"]


def test_shared_bike_rejects_unapproved_feed_host(monkeypatch):
    monkeypatch.setenv("OAP_SHARED_BIKE_ALLOWED_HOSTS", "approved.example")
    monkeypatch.setenv(
        "OAP_SHARED_BIKE_FOREST_GBFS_URL",
        "https://unapproved.example/gbfs.json",
    )
    assert shared_bike.configured_operators() == {}


def test_shared_bike_radius_is_bounded():
    try:
        shared_bike.nearby_mitcham(radius_km=99)
    except ValueError as exc:
        assert str(exc) == "invalid_radius_km"
    else:
        raise AssertionError("oversized radius should be rejected")


def test_authorized_operator_feed_uses_secret_without_exposing_it(monkeypatch):
    secret = "Bearer operator-secret-token"
    monkeypatch.setenv("OAP_SHARED_BIKE_ALLOWED_HOSTS", "feeds.example")
    monkeypatch.setenv(
        "OAP_SHARED_BIKE_FOREST_GBFS_URL",
        "https://feeds.example/london/gbfs.json",
    )
    monkeypatch.setenv("OAP_SHARED_BIKE_FOREST_AUTHORIZATION", secret)

    discovery = {
        "data": {
            "feeds": [
                {
                    "name": "vehicle_status",
                    "url": "https://feeds.example/london/vehicle_status.json",
                },
                {"name": "vehicle_types", "url": "https://feeds.example/london/vehicle_types.json"}
            ]
        }
    }
    vehicles = {
        "last_updated": time.time(),
        "data": {
            "vehicles": [
                {
                    "vehicle_id": "authorized-bike",
                    "vehicle_type_id": "electric-bike",
                    "current_fuel_percent": 0.75,
                    "lat": 51.404,
                    "lon": -0.169,
                    "is_reserved": False,
                    "is_disabled": False,
                }
            ]
        }
    }
    observed = []

    def fake_fetch(url: str, *, authorization: str = ""):
        observed.append((url, authorization))
        if url.endswith("/vehicle_types.json"):
            return {"data": {"vehicle_types": [{"vehicle_type_id": "electric-bike",
                    "form_factor": "bicycle", "propulsion_type": "electric_assist"}]}}
        return discovery if url.endswith("/gbfs.json") else vehicles

    monkeypatch.setattr(shared_bike, "_fetch_json", fake_fetch)

    result = shared_bike.nearby_mitcham(radius_km=5)
    assert observed
    assert all(auth == secret for _, auth in observed)
    assert result["operators"]["forest"]["authorized_access"] is False
    assert result["operators"]["forest"]["credential_configured"] is True
    assert result["vehicles"][0]["source"] == "operator_authorized_gbfs"

    status = shared_bike.status()
    assert status["authorized_access_configured"] is True
    assert status["authorized_access_operators"] == ["forest"]
    assert secret not in repr(status)
    assert secret not in repr(result)


def test_authorization_header_is_added_only_when_configured(monkeypatch):
    monkeypatch.setenv("OAP_SHARED_BIKE_ALLOWED_HOSTS", "feeds.example")

    captured = {}

    class FakeResponse:
        def geturl(self):
            return "https://feeds.example/feed.json"

        def read(self, _limit):
            return b'{"data": {}}'

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

    def fake_urlopen(req, timeout):
        captured["authorization"] = req.headers.get("Authorization")
        captured["timeout"] = timeout
        return FakeResponse()

    class FakeOpener:
        open = staticmethod(fake_urlopen)

    def fake_build_opener(handler):
        assert isinstance(handler, shared_bike._RejectRedirect)
        return FakeOpener()

    monkeypatch.setattr(shared_bike.urlrequest, "build_opener", fake_build_opener)

    shared_bike._fetch_json(
        "https://feeds.example/feed.json",
        authorization="Bearer abc",
    )
    assert captured["authorization"] == "Bearer abc"
    assert captured["timeout"] == shared_bike.TIMEOUT_SECONDS


    shared_bike._fetch_json("https://feeds.example/feed.json")
    assert captured["authorization"] is None


@pytest.mark.parametrize("destination", [
    "https://other.example/feed.json",
    "https://feeds.example:8443/feed.json",
    "http://feeds.example/feed.json",
    "https://feeds.example/other.json",
])
def test_redirect_handler_rejects_before_following(destination):
    req = shared_bike.urlrequest.Request(
        "https://feeds.example/feed.json", headers={"Authorization": "Bearer test"}
    )
    with pytest.raises(shared_bike.SharedBikeUnavailable, match="shared_bike_redirect_rejected"):
        shared_bike._RejectRedirect().redirect_request(req, None, 302, "Found", {}, destination)


@pytest.mark.parametrize("destination", [
    "https://other.example/vehicle_status.json",
    "https://feeds.example:8443/vehicle_status.json",
])
def test_authorized_discovery_rejects_cross_origin_before_fetch(monkeypatch, destination):
    monkeypatch.setenv("OAP_SHARED_BIKE_ALLOWED_HOSTS", "feeds.example,other.example")
    monkeypatch.setenv("OAP_SHARED_BIKE_FOREST_GBFS_URL", "https://feeds.example/gbfs.json")
    monkeypatch.setenv("OAP_SHARED_BIKE_FOREST_AUTHORIZATION", "Bearer test")
    monkeypatch.delenv("OAP_SHARED_BIKE_LIME_GBFS_URL", raising=False)
    observed = []

    def fake_fetch(url, *, authorization=""):
        observed.append((url, authorization))
        return {"data": {"feeds": [{"name": "vehicle_status", "url": destination}]}}

    monkeypatch.setattr(shared_bike, "_fetch_json", fake_fetch)
    result = shared_bike.nearby_mitcham()
    assert observed == [("https://feeds.example/gbfs.json", "Bearer test")]
    assert result["operators"]["forest"]["connected"] is False
    assert result["operators"]["forest"]["error"] == "shared_bike_credential_origin_rejected"
    assert result["vehicle_count"] == 0


@pytest.mark.parametrize("value,expected", [(0, 0), (1, 100), (0.5, 50), (True, None),
    (-0.1, None), (1.1, None), ("0.5", None), (float("nan"), None)])
def test_battery_fraction_validation(value, expected):
    assert shared_bike._battery_percent({"current_fuel_percent": value}) == expected


@pytest.mark.parametrize("stamp,expected", [(1000, True), (699, False), (1031, False),
    (None, False), (True, False), ("1970-01-01T00:16:40Z", True)])
def test_timestamp_validation(stamp, expected):
    assert shared_bike._fresh(stamp, 1000) is expected


@pytest.mark.parametrize("type_id,reported,accepted", [
    ("electric-bike", 1000, True), ("pedal-bike", 1000, False),
    (None, 1000, False), ("electric-bike", 699, False),
])
def test_vehicle_requires_electric_type_and_fresh_report(type_id, reported, accepted):
    vehicle = {"vehicle_id": "bike", "vehicle_type_id": type_id,
               "last_reported": reported, "lat": 51.404, "lon": -0.169,
               "is_reserved": False, "is_disabled": False}
    result = shared_bike._normalize_vehicle(
        "lime", vehicle, centre_lat=51.404, centre_lon=-0.169,
        radius_km=5, electric_types=frozenset({"electric-bike"}), now=1000,
    )
    assert (result is not None) is accepted


@pytest.mark.parametrize("url", [
    "https://[broken/feed.json",
    "https://feeds.example:invalid/feed.json",
    "https://feeds.example:99999/feed.json",
    "https://feeds.example/feed\n.json",
])
def test_malformed_operator_urls_fail_closed(monkeypatch, url):
    monkeypatch.setenv("OAP_SHARED_BIKE_ALLOWED_HOSTS", "feeds.example")
    assert shared_bike._validated_url(url) == ""


def test_duplicate_operator_vehicles_are_not_advertised(monkeypatch):
    monkeypatch.setenv("OAP_SHARED_BIKE_ALLOWED_HOSTS", "feeds.example")
    monkeypatch.setenv("OAP_SHARED_BIKE_LIME_GBFS_URL", "https://feeds.example/gbfs.json")
    monkeypatch.delenv("OAP_SHARED_BIKE_FOREST_GBFS_URL", raising=False)
    monkeypatch.delenv("OAP_SHARED_BIKE_LIME_AUTHORIZATION", raising=False)
    bike = {"vehicle_id": "duplicate", "vehicle_type_id": "electric-bike",
            "lat": 51.404, "lon": -0.169, "is_reserved": False, "is_disabled": False}

    def fake_fetch(url, *, authorization=""):
        if url.endswith("gbfs.json"):
            return {"data": {"feeds": [
                {"name": "vehicle_status", "url": "https://feeds.example/status.json"},
                {"name": "vehicle_types", "url": "https://feeds.example/types.json"},
            ]}}
        if url.endswith("types.json"):
            return {"data": {"vehicle_types": [
                {"vehicle_type_id": "electric-bike", "form_factor": "bicycle",
                 "propulsion_type": "electric_assist"},
            ]}}
        return {"last_updated": time.time(), "data": {"vehicles": [
            bike, dict(bike), {**bike, "vehicle_id": "unique"},
        ]}}

    monkeypatch.setattr(shared_bike, "_fetch_json", fake_fetch)
    result = shared_bike.nearby_mitcham()
    assert result["vehicle_count"] == 1
    assert result["operators"]["lime"]["nearby_count"] == 1
    assert result["vehicles"][0]["oap_vehicle_id"] == shared_bike._public_vehicle_id("lime", "unique")
    assert result["payment_enabled"] is False


@pytest.mark.parametrize("age,expected", [(0, "observed"), (301, "unknown")])
def test_parking_zone_freshness_never_grants_permission(monkeypatch, age, expected):
    monkeypatch.setenv("OAP_SHARED_BIKE_ALLOWED_HOSTS", "feeds.example")
    url = "https://feeds.example/gbfs.json"
    discovery = {"data": {"feeds": [
        {"name": "geofencing_zones", "url": "https://feeds.example/zones.json"},
    ]}}
    payload = {"last_updated": time.time() - age, "data": {"geofencing_zones": {
        "type": "FeatureCollection", "features": [{
            "type": "Feature",
            "geometry": {"type": "MultiPolygon", "coordinates": [
                [[[-0.17, 51.4], [-0.16, 51.4], [-0.16, 51.41], [-0.17, 51.4]]],
            ]},
            "properties": {"rules": [{"ride_end_allowed": False}]},
        }],
    }}}
    monkeypatch.setattr(shared_bike, "_fetch_json", lambda *args, **kwargs: payload)
    result = shared_bike._parking_zones(url, discovery, "")
    assert result["state"] == expected
    assert result["parking_permission_verified"] is False
    if expected == "observed":
        assert result["zones"][0]["rules"][0]["ride_end_allowed"] is False


def test_parking_zone_credentials_never_cross_origin(monkeypatch):
    monkeypatch.setenv("OAP_SHARED_BIKE_ALLOWED_HOSTS", "feeds.example,other.example")
    discovery = {"data": {"feeds": [
        {"name": "geofencing_zones", "url": "https://other.example/zones.json"},
    ]}}

    def forbidden_fetch(*args, **kwargs):
        pytest.fail("cross-origin zone fetch must not occur")

    monkeypatch.setattr(shared_bike, "_fetch_json", forbidden_fetch)
    result = shared_bike._parking_zones("https://feeds.example/gbfs.json", discovery, "Bearer test")
    assert result == {"state": "unknown", "parking_permission_verified": False}


@pytest.mark.parametrize("lon,lat,vehicle_type,start,end,expected", [
    (0.5, 0.5, "electric", 900, 1100, "restricted"),
    (2, 2, "electric", 900, 1100, "unknown"),
    (0.5, 0.5, "pedal", 900, 1100, "unknown"),
    (0.5, 0.5, "electric", 1100, 1200, "unknown"),
    (0.5, 0.5, "electric", 800, 1000, "unknown"),
    (0, 0.5, "electric", 900, 1100, "unknown"),
])
def test_parking_restriction_location_type_and_time(lon, lat, vehicle_type, start, end, expected):
    geometry = {"type": "MultiPolygon", "coordinates": [
        [[[0, 0], [1, 0], [1, 1], [0, 1], [0, 0]]],
    ]}
    evidence = {"state": "observed", "last_updated": 1000, "zones": [
        {"geometry": geometry, "rules": [{"ride_end_allowed": True}]},
        {"geometry": geometry, "start": start, "end": end,
         "rules": [{"vehicle_type_ids": ["electric"], "ride_end_allowed": False}]},
    ]}
    assert shared_bike._parking_restriction(evidence, lon, lat, vehicle_type, 1000) == expected


def test_parking_restriction_polygon_hole_and_invalid_ring():
    geometry = {"type": "MultiPolygon", "coordinates": [[
        [[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]],
        [[1, 1], [3, 1], [3, 3], [1, 3], [1, 1]],
    ]]}
    assert shared_bike._zone_contains(geometry, 0.5, 0.5)
    assert not shared_bike._zone_contains(geometry, 2, 2)
    geometry["coordinates"][0][0].pop()
    with pytest.raises(ValueError, match="unclosed_ring"):
        shared_bike._zone_contains(geometry, 0.5, 0.5)


@pytest.mark.parametrize("ring", [
    [[0, 0], [1, 1], [2, 2], [0, 0]],
    [[0, 0], [1, 0], [1, 0], [0, 0]],
    [[0, 0], [1, 1], [0, 1], [1, 0], [0, 0]],
])
def test_degenerate_geofence_ring_is_rejected(ring):
    with pytest.raises(ValueError, match="degenerate_ring"):
        shared_bike._ring_contains(ring, 0.2, 0.3)


@pytest.mark.parametrize("coordinates", [
    [[[[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]],
      [[5, 5], [6, 5], [6, 6], [5, 6], [5, 5]]]],
    [[[[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]]],
     [[[2, 2], [6, 2], [6, 6], [2, 6], [2, 2]]]],
])
def test_invalid_multipolygon_topology(coordinates):
    with pytest.raises(ValueError, match="invalid_topology"):
        shared_bike._zone_contains(
            {"type": "MultiPolygon", "coordinates": coordinates}, 0.5, 0.5,
        )


@pytest.mark.parametrize("url", [
    "javascript:alert(1)", "http://rent.example/bike", "https://evil.example/bike",
    "https://rent.example@evil.example/bike", "https://rent.example:8443/bike",
    "https://rent.example/bike#fragment", "https://rent.example/bike\n",
])
def test_rental_handoff_rejects_untrusted_urls(monkeypatch, url):
    monkeypatch.setenv("OAP_SHARED_BIKE_LIME_RENTAL_HOSTS", "rent.example")
    assert shared_bike._rental_uri("lime", url) == ""


def test_rental_handoff_requires_operator_specific_approval(monkeypatch):
    url = "https://rent.example/bike?id=123"
    monkeypatch.setenv("OAP_SHARED_BIKE_LIME_RENTAL_HOSTS", "rent.example")
    monkeypatch.delenv("OAP_SHARED_BIKE_FOREST_RENTAL_HOSTS", raising=False)
    assert shared_bike._rental_uri("lime", url) == url
    assert shared_bike._rental_uri("forest", url) == ""


@pytest.mark.parametrize("reachable", [True, False])
def test_commercial_permission_fails_closed(monkeypatch, reachable):
    monkeypatch.setattr(
        shared_bike.transport_execution_evidence, "status",
        lambda: {"store_reachable": reachable, "all_authorised": True},
    )
    monkeypatch.setenv("OAP_SHARED_BIKE_LIME_AUTHORIZATION", "test-secret")
    result = shared_bike.commercial_permission_status()
    assert result["evidence_store_reachable"] is reachable
    assert result["operators"]["lime"]["credential_configured"] is True
    for permission in result["operators"].values():
        assert permission["commercial_access_verified"] is False
        assert permission["commission_enabled"] is False
        assert permission["booking_execution_enabled"] is False
    assert "test-secret" not in str(result)


def test_final_feed_port_change_rejected(monkeypatch):
    monkeypatch.setenv("OAP_SHARED_BIKE_ALLOWED_HOSTS", "feeds.example")

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def geturl(self):
            return "https://feeds.example:8443/feed.json"

    class Opener:
        def open(self, *args, **kwargs):
            return Response()

    monkeypatch.setattr(shared_bike.urlrequest, "build_opener", lambda *args: Opener())
    with pytest.raises(shared_bike.SharedBikeUnavailable, match="redirect_rejected"):
        shared_bike._fetch_json("https://feeds.example/feed.json", authorization="secret")
