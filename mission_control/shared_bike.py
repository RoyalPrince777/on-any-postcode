"""Read-only shared e-bike discovery adapter for OAP Transport.

Consumes operator-published GBFS discovery and vehicle feeds when explicitly
configured. It does not unlock, lock, reserve, charge, dispatch or modify bikes.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import os
import time
from datetime import datetime
from typing import Any
from urllib import parse as urlparse
from urllib import request as urlrequest

from shapely.errors import GEOSException
from shapely.geometry import shape

from . import transport_execution_evidence

TIMEOUT_SECONDS = 6
MAX_BYTES = 2 * 1024 * 1024
MITCHAM_CENTRE = (51.4036, -0.1687)
DEFAULT_RADIUS_KM = 5.0
MAX_RADIUS_KM = 12.0
MAX_FEED_AGE_SECONDS = 300
MAX_CLOCK_SKEW_SECONDS = 30

_OPERATOR_ENV = {
    "lime": "OAP_SHARED_BIKE_LIME_GBFS_URL",
    "forest": "OAP_SHARED_BIKE_FOREST_GBFS_URL",
}
_OPERATOR_AUTH_ENV = {
    "lime": "OAP_SHARED_BIKE_LIME_AUTHORIZATION",
    "forest": "OAP_SHARED_BIKE_FOREST_AUTHORIZATION",
}


class SharedBikeUnavailable(RuntimeError):
    pass


def _allowed_hosts() -> frozenset[str]:
    return frozenset(
        item.strip().casefold()
        for item in os.environ.get("OAP_SHARED_BIKE_ALLOWED_HOSTS", "").split(",")
        if item.strip()
    )


def _validated_url(value: object) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    try:
        parsed = urlparse.urlparse(raw)
        host = str(parsed.hostname or "").casefold()
        _ = parsed.port
    except ValueError:
        return ""
    if (
        parsed.scheme != "https"
        or not host
        or any(ord(char) <= 32 or ord(char) == 127 for char in raw)
        or parsed.username
        or parsed.password
        or parsed.fragment
        or host not in _allowed_hosts()
    ):
        return ""
    return raw


def configured_operators() -> dict[str, str]:
    return {
        operator: url
        for operator, env_name in _OPERATOR_ENV.items()
        if (url := _validated_url(os.environ.get(env_name, "")))
    }


def _operator_authorization(operator: str) -> str:
    env_name = _OPERATOR_AUTH_ENV.get(operator, "")
    return str(os.environ.get(env_name, "") if env_name else "").strip()


class _RejectRedirect(urlrequest.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise SharedBikeUnavailable("shared_bike_redirect_rejected")


def _origin(url: str) -> tuple[str, str, int]:
    parsed = urlparse.urlparse(url)
    return (parsed.scheme, str(parsed.hostname or "").casefold(), parsed.port or 443)


def _fetch_json(url: str, *, authorization: str = "") -> dict[str, Any]:
    parsed = urlparse.urlparse(url)
    expected_host = str(parsed.hostname or "").casefold()
    if not _validated_url(url):
        raise SharedBikeUnavailable("shared_bike_feed_rejected")
    headers = {
        "Accept": "application/json",
        "User-Agent": "ON-ANY-POSTCODE-SharedBike/1.0",
    }
    if authorization:
        headers["Authorization"] = authorization
    req = urlrequest.Request(url, headers=headers)
    try:
        with urlrequest.build_opener(_RejectRedirect()).open(req, timeout=TIMEOUT_SECONDS) as response:
            final = urlparse.urlparse(response.geturl())
            if (
                final.scheme != "https"
                or str(final.hostname or "").casefold() != expected_host
            ):
                raise SharedBikeUnavailable("shared_bike_redirect_rejected")
            body = response.read(MAX_BYTES + 1)
    except SharedBikeUnavailable:
        raise
    except OSError as exc:
        raise SharedBikeUnavailable("shared_bike_feed_unavailable") from exc
    if len(body) > MAX_BYTES:
        raise SharedBikeUnavailable("shared_bike_feed_too_large")
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SharedBikeUnavailable("shared_bike_feed_invalid_json") from exc
    if not isinstance(payload, dict):
        raise SharedBikeUnavailable("shared_bike_feed_invalid")
    return payload


def _feeds(payload: dict[str, Any]) -> list[dict[str, Any]]:
    data = payload.get("data")
    if isinstance(data, dict):
        feeds = data.get("feeds")
        if isinstance(feeds, list):
            return [item for item in feeds if isinstance(item, dict)]
        for value in data.values():
            if isinstance(value, dict) and isinstance(value.get("feeds"), list):
                return [item for item in value["feeds"] if isinstance(item, dict)]
    return []


def _vehicle_feed_url(discovery_url: str, discovery: dict[str, Any]) -> str:
    names = ("vehicle_status", "free_bike_status")
    for item in _feeds(discovery):
        if str(item.get("name") or "") in names:
            return _validated_url(item.get("url"))
    raise SharedBikeUnavailable("shared_bike_vehicle_feed_missing")


def _fresh(value: object, now: float) -> bool:
    try:
        if type(value) in (int, float):
            stamp = float(value)
        elif isinstance(value, str):
            parsed = datetime.fromisoformat(value)
            if parsed.tzinfo is None:
                return False
            stamp = parsed.timestamp()
        else:
            return False
    except (ValueError, OverflowError, OSError):
        return False
    return -MAX_CLOCK_SKEW_SECONDS <= now - stamp <= MAX_FEED_AGE_SECONDS


def _battery_percent(vehicle: dict[str, Any]) -> float | None:
    value = vehicle.get("current_fuel_percent")
    if type(value) in (int, float) and 0 <= value <= 1:
        return round(value * 100, 2)
    return None


def _vehicles(payload: dict[str, Any]) -> list[dict[str, Any]]:
    data = payload.get("data")
    if not isinstance(data, dict):
        return []
    for key in ("vehicles", "bikes"):
        value = data.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]
    for value in data.values():
        if isinstance(value, dict):
            for key in ("vehicles", "bikes"):
                items = value.get(key)
                if isinstance(items, list):
                    return [item for item in items if isinstance(item, dict)]
    return []


def _distance_km(lat: float, lon: float, target_lat: float, target_lon: float) -> float:
    radius = 6371.0088
    p1 = math.radians(lat)
    p2 = math.radians(target_lat)
    dp = math.radians(target_lat - lat)
    dl = math.radians(target_lon - lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    h = min(1.0, max(0.0, h))
    return radius * 2 * math.atan2(math.sqrt(h), math.sqrt(1 - h))


def _public_vehicle_id(operator: str, raw_id: object) -> str:
    digest = hashlib.sha256(f"{operator}:{raw_id}".encode()).hexdigest()[:12]
    return f"oap-bike-{digest}"


def _rental_uri(operator: str, value: object) -> str:
    """Only explicitly configured operator HTTPS handoff hosts are trusted."""
    if operator not in _OPERATOR_ENV or not isinstance(value, str):
        return ""
    if not value or len(value) > 500 or any(
        ord(char) <= 32 or ord(char) >= 127 or char == "\\"
        for char in value
    ):
        return ""
    hosts = frozenset(
        item.strip().casefold()
        for item in os.environ.get(
            f"OAP_SHARED_BIKE_{operator.upper()}_RENTAL_HOSTS", ""
        ).split(",") if item.strip()
    )
    try:
        parsed = urlparse.urlsplit(value)
        if (
            parsed.scheme != "https" or parsed.hostname not in hosts
            or parsed.port not in (None, 443) or parsed.username is not None
            or parsed.password is not None or parsed.fragment
        ):
            return ""
    except ValueError:
        return ""
    return value


def _normalize_vehicle(
    operator: str,
    vehicle: dict[str, Any],
    *,
    centre_lat: float,
    centre_lon: float,
    radius_km: float,
    source: str = "operator_public_gbfs",
    electric_types: frozenset[str] = frozenset(),
    now: float | None = None,
) -> dict[str, Any] | None:
    type_id = vehicle.get("vehicle_type_id")
    if not isinstance(type_id, str) or type_id not in electric_types:
        return None
    if "last_reported" in vehicle and not _fresh(
        vehicle["last_reported"], now if now is not None else time.time()
    ):
        return None
    # Availability must be explicit; missing or malformed flags fail closed.
    if any(type(vehicle.get(key)) not in (bool, int) or vehicle.get(key) != 0
           for key in ("is_reserved", "is_disabled")):
        return None
    try:
        lat = float(vehicle.get("lat"))
        lon = float(vehicle.get("lon"))
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    distance = _distance_km(centre_lat, centre_lon, lat, lon)
    if distance > radius_km:
        return None
    raw_id = vehicle.get("vehicle_id") or vehicle.get("bike_id") or vehicle.get("id")
    rental_uris = vehicle.get("rental_uris") if isinstance(vehicle.get("rental_uris"), dict) else {}
    if not isinstance(raw_id, str) or not raw_id.strip() or len(raw_id) > 512:
        return None
    return {
        "oap_vehicle_id": _public_vehicle_id(operator, raw_id),
        "operator": operator,
        "battery_percent": _battery_percent(vehicle),
        "latitude": round(lat, 6),
        "longitude": round(lon, 6),
        "distance_km": round(distance, 2),
        "reserved": bool(vehicle.get("is_reserved")),
        "disabled": bool(vehicle.get("is_disabled")),
        "rental_uri_android": _rental_uri(operator, rental_uris.get("android")),
        "rental_uri_ios": _rental_uri(operator, rental_uris.get("ios")),
        "rental_uri_web": _rental_uri(operator, rental_uris.get("web")),
        "source": source,
        "read_only": True,
        "unlock_performed": False,
        "lock_performed": False,
        "reservation_performed": False,
        "payment_performed": False,
        "motor_control_performed": False,
    }


def _parking_zones(discovery_url, discovery, authorization):
    """Return conservative operator zone evidence, never parking permission."""
    unknown = {"state": "unknown", "parking_permission_verified": False}
    entry = next((item for item in _feeds(discovery)
                  if item.get("name") == "geofencing_zones"), None)
    if entry is None:
        return unknown
    url = _validated_url(entry.get("url"))
    if not url or (authorization and _origin(url) != _origin(discovery_url)):
        return unknown
    try:
        payload = _fetch_json(url, authorization=authorization)
    except SharedBikeUnavailable:
        return unknown
    if not _fresh(payload.get("last_updated"), time.time()):
        return unknown
    data = payload.get("data")
    collection = data.get("geofencing_zones") if isinstance(data, dict) else None
    if not isinstance(collection, dict) or collection.get("type") != "FeatureCollection":
        return unknown
    features = collection.get("features")
    if not isinstance(features, list) or len(features) > 500:
        return unknown
    zones = []
    for feature in features:
        if not isinstance(feature, dict) or feature.get("type") != "Feature":
            return unknown
        geometry = feature.get("geometry")
        properties = feature.get("properties")
        if not isinstance(geometry, dict) or geometry.get("type") != "MultiPolygon":
            return unknown
        if not isinstance(properties, dict):
            return unknown
        rules = properties.get("rules")
        if not isinstance(rules, list) or not all(isinstance(rule, dict) for rule in rules):
            return unknown
        # Keep the original geometry and rules as operator evidence, not a
        # point-in-zone decision. Time windows and type precedence need evaluation.
        zones.append({"geometry": geometry, "rules": rules,
                      "name": str(properties.get("name") or "")[:120],
                      "start": properties.get("start"), "end": properties.get("end")})
    return {"state": "observed", "parking_permission_verified": False,
            "last_updated": payload["last_updated"], "zones": zones}


def _ring_contains(ring, lon, lat):
    if not isinstance(ring, list) or not 4 <= len(ring) <= 10000:
        raise ValueError("invalid_ring")
    points = []
    for point in ring:
        if not isinstance(point, list) or len(point) != 2:
            raise ValueError("invalid_point")
        x, y = point
        if type(x) not in (int, float) or type(y) not in (int, float):
            raise ValueError("invalid_coordinate")
        if not (-180 <= x <= 180 and -90 <= y <= 90):
            raise ValueError("invalid_coordinate")
        points.append((x, y))
    if points[0] != points[-1]:
        raise ValueError("unclosed_ring")
    if len(set(points[:-1])) < 3 or len(set(points[:-1])) != len(points) - 1:
        raise ValueError("degenerate_ring")
    area = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in itertools.pairwise(points))
    if abs(area) <= 1e-12:
        raise ValueError("degenerate_ring")
    inside = False
    for (x1, y1), (x2, y2) in itertools.pairwise(points):
        if abs(x2 - x1) > 180:
            raise ValueError("unsupported_antimeridian")
        cross = (lon - x1) * (y2 - y1) - (lat - y1) * (x2 - x1)
        if abs(cross) <= 1e-12 and min(x1, x2) <= lon <= max(x1, x2) and min(y1, y2) <= lat <= max(y1, y2):
            raise ValueError("boundary_uncertain")
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def _zone_contains(geometry, lon, lat):
    if geometry.get("type") != "MultiPolygon":
        raise ValueError("unsupported_geometry")
    polygons = geometry.get("coordinates")
    if not isinstance(polygons, list) or not polygons:
        raise ValueError("invalid_polygons")
    matches = []
    for polygon in polygons:
        if not isinstance(polygon, list) or not polygon:
            raise ValueError("invalid_polygon")
        rings = [_ring_contains(ring, lon, lat) for ring in polygon]
        matches.append(rings[0] and not any(rings[1:]))
    try:
        topology = shape(geometry)
        if topology.is_empty or not topology.is_valid:
            raise ValueError("invalid_topology")
    except GEOSException as exc:
        raise ValueError("invalid_topology") from exc
    return any(matches)


def _zone_timestamp(value):
    if type(value) in (int, float) and math.isfinite(value):
        return float(value)
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is not None:
            return parsed.timestamp()
    raise ValueError("invalid_zone_timestamp")


def _parking_restriction(evidence, lon, lat, vehicle_type, now):
    """Report explicit restrictions only; absence never grants permission."""
    if evidence.get("state") != "observed" or not _fresh(evidence.get("last_updated"), now):
        return "unknown"
    restricted = False
    try:
        for zone in evidence["zones"]:
            if not _zone_contains(zone["geometry"], lon, lat):
                continue
            start = zone.get("start")
            end = zone.get("end")
            lower = _zone_timestamp(start) if start is not None else -math.inf
            upper = _zone_timestamp(end) if end is not None else math.inf
            if lower > upper:
                return "unknown"
            if not lower <= now < upper:
                continue
            for rule in zone["rules"]:
                types = rule.get("vehicle_type_ids")
                if types is not None:
                    if not isinstance(types, list) or not all(isinstance(item, str) for item in types):
                        return "unknown"
                    if types and vehicle_type not in types:
                        continue
                if rule.get("ride_end_allowed") is False:
                    restricted = True
    except (ValueError, TypeError, KeyError, OverflowError, OSError):
        return "unknown"
    return "restricted" if restricted else "unknown"


def nearby_mitcham(*, radius_km: object = DEFAULT_RADIUS_KM) -> dict[str, Any]:
    try:
        radius = float(radius_km)
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid_radius_km") from exc
    if not 0.5 <= radius <= MAX_RADIUS_KM:
        raise ValueError("invalid_radius_km")

    operators = configured_operators()
    results: list[dict[str, Any]] = []
    operator_state: dict[str, dict[str, Any]] = {}
    for operator, discovery_url in operators.items():
        authorization = _operator_authorization(operator)
        source = "operator_authorized_gbfs" if authorization else "operator_public_gbfs"
        try:
            discovery = _fetch_json(discovery_url, authorization=authorization)
            vehicle_url = _vehicle_feed_url(discovery_url, discovery)
            if not vehicle_url:
                raise SharedBikeUnavailable("shared_bike_feed_rejected")
            if authorization and _origin(vehicle_url) != _origin(discovery_url):
                raise SharedBikeUnavailable("shared_bike_credential_origin_rejected")
            type_url = next(
                (_validated_url(item.get("url")) for item in _feeds(discovery)
                 if item.get("name") == "vehicle_types"), ""
            )
            if not type_url:
                raise SharedBikeUnavailable("shared_bike_vehicle_types_missing")
            if authorization and _origin(type_url) != _origin(discovery_url):
                raise SharedBikeUnavailable("shared_bike_credential_origin_rejected")
            types = _fetch_json(type_url, authorization=authorization).get("data")
            entries = types.get("vehicle_types") if isinstance(types, dict) else None
            if not isinstance(entries, list):
                raise SharedBikeUnavailable("shared_bike_vehicle_types_invalid")
            electric_types = frozenset(
                item["vehicle_type_id"] for item in entries
                if isinstance(item, dict)
                and isinstance(item.get("vehicle_type_id"), str)
                and item.get("form_factor") == "bicycle"
                and item.get("propulsion_type") in ("electric", "electric_assist")
            )
            payload = _fetch_json(vehicle_url, authorization=authorization)
            now = time.time()
            if not _fresh(payload.get("last_updated"), now):
                raise SharedBikeUnavailable("shared_bike_feed_stale")
            parking_zones = _parking_zones(discovery_url, discovery, authorization)
            before = len(results)
            seen: set[str] = set()
            duplicates: set[str] = set()
            operator_results: list[dict[str, Any]] = []
            for vehicle in _vehicles(payload):
                normalized = _normalize_vehicle(
                    operator,
                    vehicle,
                    centre_lat=MITCHAM_CENTRE[0],
                    centre_lon=MITCHAM_CENTRE[1],
                    radius_km=radius,
                    source=source,
                    electric_types=electric_types,
                    now=now,
                )
                if normalized is not None:
                    normalized["parking_restriction"] = _parking_restriction(
                        parking_zones, float(vehicle["lon"]), float(vehicle["lat"]),
                        vehicle["vehicle_type_id"], time.time(),
                    )
                    vehicle_id = normalized["oap_vehicle_id"]
                    if vehicle_id in seen:
                        duplicates.add(vehicle_id)
                    seen.add(vehicle_id)
                    operator_results.append(normalized)
            results.extend(item for item in operator_results
                           if item["oap_vehicle_id"] not in duplicates)
            operator_state[operator] = {
                "connected": True,
                "nearby_count": len(results) - before,
                "parking_zones": parking_zones,
                "feed_type": "GBFS",
                "authorized_access": bool(authorization),
            }
        except SharedBikeUnavailable as exc:
            operator_state[operator] = {
                "connected": False,
                "nearby_count": 0,
                "error": str(exc)[:80],
                "feed_type": "GBFS",
                "authorized_access": bool(authorization),
            }

    results.sort(key=lambda item: (float(item["distance_km"]), str(item["operator"])))
    return {
        "product": "OAP Shared E-Bikes",
        "area": "Mitcham",
        "postcode": "CR4",
        "centre": {"latitude": MITCHAM_CENTRE[0], "longitude": MITCHAM_CENTRE[1]},
        "radius_km": radius,
        "configured_operator_count": len(operators),
        "operators": operator_state,
        "vehicle_count": len(results),
        "vehicles": results[:200],
        "public_discovery_only": True,
        "operator_control_authorised": False,
        "unlock_enabled": False,
        "lock_enabled": False,
        "reservation_enabled": False,
        "payment_enabled": False,
        "motor_control_enabled": False,
        "human_authority_final": True,
    }


def commercial_permission_status() -> dict[str, Any]:
    """Reviewed references never equal independently authenticated operator authority."""
    evidence = transport_execution_evidence.status()
    return {
        "evidence_store_reachable": evidence.get("store_reachable") is True,
        "operators": {
            operator: {
                "feed_configured": operator in configured_operators(),
                "credential_configured": bool(_operator_authorization(operator)),
                "commercial_access_verified": False,
                "commission_enabled": False,
                "booking_execution_enabled": False,
            }
            for operator in _OPERATOR_ENV
        },
        "external_authenticity_verified": False,
        "human_authority_final": True,
    }


def status() -> dict[str, Any]:
    configured = configured_operators()
    authorized = sorted(
        operator for operator in configured
        if _operator_authorization(operator)
    )
    return {
        "product": "OAP Shared E-Bikes",
        "area": "Mitcham / CR4",
        "protocol": "GBFS",
        "configured_operators": sorted(configured),
        "configured_operator_count": len(configured),
        "public_discovery_ready": True,
        "feed_configured": bool(configured),
        "authorized_access_configured": bool(authorized),
        "authorized_access_operators": authorized,
        "live_feed_connected": False,
        "commercial_permissions": commercial_permission_status(),
        "operator_control_authorised": False,
        "unlock_enabled": False,
        "lock_enabled": False,
        "reservation_enabled": False,
        "payment_enabled": False,
        "motor_control_enabled": False,
        "truth_boundary": (
            "Operator-authorized or public availability and operator-provided rental links only. "
            "Authorization secrets are never returned. No bike control, reservation, billing "
            "or motor commands without explicit operator authority."
        ),
        "human_authority_final": True,
    }
