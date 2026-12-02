"""Canonical public Map Intelligence routes.

One public map door. Town/postcode suggestions, source-backed places,
read-only OAP-owned routing and first-party road-network vector tiles are
exposed here. Booking remains separate.
"""
from __future__ import annotations

from pathlib import Path
from urllib import parse as urlparse

from flask import (
    Blueprint,
    Response,
    jsonify,
    make_response,
    redirect,
    render_template,
    request,
    send_from_directory,
)

from . import (
    atlas_live_sources,
    live_road_intelligence,
    local_map_intelligence,
    local_osm_roads,
    location_intelligence,
    map_live_pattern,
    mobility_provider_intelligence,
    road_tile_geometry,
    routing,
    routing_federation,
    web_security,
)

bp = Blueprint("on_any_place", __name__)

_PUBLIC_MAP_ASSETS = frozenset({
    "oap_map_navigation.css",
    "oap_map_navigation.js",
    "oap_os_map_bridge.js",
})
_PUBLIC_MAP_ASSET_DIR = Path(__file__).resolve().parent / "static"

_ROUTE_ANCHORS: dict[str, dict[str, object]] = {
    "mitcham": {
        "query": "Mitcham",
        "postcode": "CR4",
        "borough": "Merton",
        "county": "Greater London",
        "country": "United Kingdom",
        "continent": "Europe",
        "global": "Global",
        "universe": "Universe",
        "latitude": 51.4036,
        "longitude": -0.1687,
        "provider": "OAP London route anchor",
    },
    "cr4": {
        "query": "Mitcham",
        "postcode": "CR4",
        "borough": "Merton",
        "county": "Greater London",
        "country": "United Kingdom",
        "continent": "Europe",
        "global": "Global",
        "universe": "Universe",
        "latitude": 51.4036,
        "longitude": -0.1687,
        "provider": "OAP London route anchor",
    },
    "london bridge": {
        "query": "London Bridge",
        "postcode": "SE1",
        "borough": "Southwark",
        "county": "Greater London",
        "country": "United Kingdom",
        "continent": "Europe",
        "global": "Global",
        "universe": "Universe",
        "latitude": 51.5079,
        "longitude": -0.0877,
        "provider": "OAP London route anchor",
    },
}


def _route_location(value: str) -> dict[str, object]:
    key = " ".join(str(value or "").strip().casefold().split())
    anchor = _ROUTE_ANCHORS.get(key)
    if anchor is not None:
        return dict(anchor)
    return location_intelligence.lookup(value)


def _no_store(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def _with_defaults(path: str) -> dict[str, object]:
    values = dict(request.args)
    if path.endswith("spots"):
        values.setdefault("category", "spots")
    elif path.endswith("events"):
        values.setdefault("category", "events")
    elif path.endswith("on-any-route") or path.endswith("routes"):
        values.setdefault("category", "routes")
    elif path.endswith("on-any-ride") or path.endswith("ride"):
        values.setdefault("profile", "ride"); values.setdefault("category", "ride_requests")
    elif path.endswith("on-any-drop") or path.endswith("drop"):
        values.setdefault("profile", "drop"); values.setdefault("category", "drop_requests")
    elif path.endswith("live-pattern"):
        values.setdefault("category", "traffic_signals")
    return values


def _place_suggestions(query: str) -> list[dict[str, object]]:
    term = " ".join(str(query or "").strip().split())[:80]
    if len(term) < 2:
        return []
    params = urlparse.urlencode({"name": term, "count": 8, "language": "en", "format": "json"})
    try:
        payload = location_intelligence._json(
            "https://geocoding-api.open-meteo.com/v1/search?" + params,
            "geocoding-api.open-meteo.com",
        )
    except (ValueError, location_intelligence.LocationUnavailable):
        return []
    results = payload.get("results")
    if not isinstance(results, list):
        return []
    suggestions: list[dict[str, object]] = []
    for item in results[:8]:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        country = str(item.get("country") or "").strip()
        admin = str(item.get("admin1") or item.get("admin2") or "").strip()
        if not name:
            continue
        suggestions.append({
            "label": ", ".join(part for part in (name, admin, country) if part),
            "value": name,
            "country": country,
            "latitude": item.get("latitude"),
            "longitude": item.get("longitude"),
        })
    return suggestions


def _road_sequence(route: dict[str, object]) -> list[str]:
    roads: list[str] = []
    for step in route.get("steps", []) if isinstance(route.get("steps"), list) else []:
        if not isinstance(step, dict):
            continue
        name = " ".join(str(step.get("name") or "").split())[:120]
        if name and (not roads or roads[-1] != name):
            roads.append(name)
        if len(roads) >= 30:
            break
    return roads


@bp.get("/map-intelligence/assets/<path:filename>")
def map_intelligence_asset(filename: str):
    """Serve only the public map runtime assets without exposing private Mission Control static files."""
    safe_name = str(filename or "").strip()
    if safe_name not in _PUBLIC_MAP_ASSETS:
        return make_response("", 404)
    response = make_response(send_from_directory(_PUBLIC_MAP_ASSET_DIR, safe_name))
    response.headers["Cache-Control"] = "no-cache, max-age=0, must-revalidate"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@bp.get("/map-intelligence/suggest")
def map_intelligence_suggest():
    response = jsonify({"suggestions": _place_suggestions(request.args.get("q", ""))})
    response.headers["Cache-Control"] = "private, max-age=60"
    return response


@bp.get("/map-intelligence/places")
def map_intelligence_places():
    query = request.args.get("q") or request.args.get("location") or "Mitcham"
    result = atlas_live_sources.fetch_places(query)
    response = jsonify({
        "component": "Map Intelligence Places",
        "query": result.get("query"),
        "results": result.get("results", []),
        "result_count": result.get("result_count", 0),
        "source": result.get("adapter"),
        "source_timestamp": result.get("fetched_at"),
        "attribution": result.get("attribution"),
        "freshness": "timestamped" if result.get("fetched_at") else "unavailable",
        "source_backed": bool(result.get("can_claim_live_now")),
        "hidden_tracking": False,
        "payment_capture": False,
        "dispatch": False,
    })
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/map-intelligence/road-tiles/<int:z>/<int:x>/<int:y>.mvt")
def map_intelligence_road_tile(z: int, x: int, y: int):
    """Proxy one OAP-owned OSRM road-network tile through the public map origin."""
    profile = str(request.args.get("profile") or "driving")[:20]
    try:
        body, content_type = routing.road_tile(x=x, y=y, zoom=z, profile=profile)
    except ValueError as exc:
        return jsonify({"error": {"code": str(exc)[:80]}}), 400
    except routing.RoutingUnavailable as exc:
        return jsonify({"error": {"code": str(exc)[:100] or "road_tile_unavailable"}}), 503
    response = Response(body, status=200, mimetype=content_type or "application/x-protobuf")
    response.headers["Cache-Control"] = "public, max-age=300, stale-while-revalidate=60"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-OAP-Map-Source"] = "first-party-routing-graph"
    response.headers["X-OAP-Routing-Authority"] = "owned"
    return response


@bp.get("/map-intelligence/road-geometry/<int:z>/<int:x>/<int:y>")
def map_intelligence_road_geometry(z: int, x: int, y: int):
    """Return bounded decoded road linework for the first-party map renderer."""
    profile = str(request.args.get("profile") or "driving")[:20]
    try:
        payload = road_tile_geometry.tile_lines(x=x, y=y, zoom=z, profile=profile)
    except ValueError as exc:
        return jsonify({"error": {"code": str(exc)[:80]}}), 400
    except routing.RoutingUnavailable as exc:
        return jsonify({"error": {"code": str(exc)[:100] or "road_geometry_unavailable"}}), 503
    response = jsonify(payload)
    response.headers["Cache-Control"] = "public, max-age=300, stale-while-revalidate=60"
    response.headers["X-OAP-Map-Source"] = "first-party-routing-graph"
    return response


@bp.get("/map-intelligence/local-roads")
def map_intelligence_local_roads():
    """Read the existing imported OSM source when routing tiles are missing."""
    try:
        values = {
            key: float(request.args[key])
            for key in ("west", "south", "east", "north")
        }
        payload = local_osm_roads.road_lines(**values)
    except (KeyError, TypeError, ValueError, local_osm_roads.LocalRoadsUnavailable) as exc:
        code = (
            "invalid_bounds"
            if isinstance(exc, (KeyError, TypeError)) or str(exc) in {
                "invalid_bounds", "bounds_too_large",
            }
            else "local_osm_roads_unavailable"
        )
        response = jsonify({"error": {"code": code}, "routing_verified": False})
        response.status_code = 400 if code == "invalid_bounds" else 503
    else:
        response = jsonify(payload)
        response.headers["X-OAP-Map-Source"] = "existing-local-osm-import"
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@bp.get("/map-intelligence/live-pattern")
def map_intelligence_live_pattern():
    query = request.args.get("q") or request.args.get("location") or ""
    live_status = map_live_pattern.status()
    response = jsonify({
        "component": "OAP Live Pattern",
        "reports": map_live_pattern.reports(query),
        "status": live_status,
        "authority_verified_feed": bool(live_status.get("authority_verified_feed")),
        "advisory_only": True,
        "automatic_rerouting": False,
    })
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.post("/map-intelligence/live-pattern")
def map_intelligence_live_pattern_report():
    if not web_security.csrf_valid(request):
        return jsonify({"error": {"code": "csrf_failed"}}), 403
    payload = request.get_json(silent=True) if request.is_json else request.form
    try:
        report = map_live_pattern.add_report(
            area=payload.get("area"),
            road=payload.get("road"),
            kind=payload.get("kind"),
            note=payload.get("note"),
        )
    except ValueError as exc:
        return jsonify({"error": {"code": str(exc)[:80]}}), 400
    response = jsonify({"report": report, "advisory_only": True, "authority_verified": False})
    response.headers["Cache-Control"] = "no-store"
    return response, 201


@bp.get("/map-intelligence/oap-adapter")
@bp.get("/map-intelligence/mobility-providers")
def map_intelligence_mobility_providers():
    payload = mobility_provider_intelligence.status()
    values = request.args
    try:
        if values.get("start_latitude") and values.get("start_longitude"):
            payload["uber_estimates"] = mobility_provider_intelligence.estimates(
                start_latitude=float(values["start_latitude"]),
                start_longitude=float(values["start_longitude"]),
                end_latitude=float(values["end_latitude"]) if values.get("end_latitude") else None,
                end_longitude=float(values["end_longitude"]) if values.get("end_longitude") else None,
            )
    except (ValueError, RuntimeError) as exc:
        payload["uber_estimates"] = {
            "state": "unavailable",
            "reason": str(exc)[:100],
            "live_ready": False,
        }
    response = jsonify(payload)
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/map-intelligence/smi-21")
def map_intelligence_smi_21():
    response = jsonify(local_map_intelligence.smi_21_state())
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/map-intelligence/status")
def map_intelligence_status():
    route_status = routing.status()
    federation_status = routing_federation.status()
    place_status = atlas_live_sources.status()
    readiness = local_map_intelligence.readiness_state()
    return _no_store(make_response(jsonify({
        "component": "Map Intelligence",
        "routing_provider": route_status.get("provider_ownership"),
        "routing_runtime_verified": route_status.get("runtime_verified"),
        "route_geometry": bool(route_status.get("geometry_exposed")),
        "road_vector_tiles": bool(route_status.get("road_vector_tiles")),
        "road_vector_tile_min_zoom": route_status.get("road_vector_tile_min_zoom"),
        "road_tile_template": "/map-intelligence/road-tiles/{z}/{x}/{y}.mvt",
        "road_geometry_template": "/map-intelligence/road-geometry/{z}/{x}/{y}",
        "first_party_road_renderer": True,
        "turn_by_turn": bool(readiness.get("turn_by_turn_software_ready")),
        "voice_turn_guidance": bool(readiness.get("voice_turn_guidance_ready")),
        "off_route_reroute": bool(readiness.get("off_route_reroute_ready")),
        "dynamic_live_eta": bool(readiness.get("dynamic_live_eta_ready")),
        "traffic_layer": bool(readiness.get("traffic_layer_ready")),
        "reroute_signal": bool(readiness.get("reroute_signal_ready")),
        "continuous_speed_coverage_proven": bool(readiness.get("continuous_speed_coverage_proven")),
        "uk_wide_live_traffic_proven": bool(readiness.get("uk_wide_live_traffic_proven")),
        "vehicle_telemetry_integration_proven": bool(readiness.get("vehicle_telemetry_integration_proven")),
        "software_navigation_green": bool(readiness.get("software_navigation_green")),
        "live_disruption_authority_proven": bool(readiness.get("live_disruption_authority_proven")),
        "opening_hours_source_proven": bool(readiness.get("opening_hours_source_proven")),
        "open_now_evaluator_ready": bool(readiness.get("open_now_evaluator_ready")),
        "event_inventory_source_proven": bool(readiness.get("event_inventory_source_proven")),
        "first_party_listing_photo_proven": bool(readiness.get("first_party_listing_photo_proven")),
        "business_owner_listing_tools_ready": bool(readiness.get("business_owner_listing_tools_ready")),
        "war_room_proof_runner_pass": bool(readiness.get("war_room_proof_runner_pass")),
        "remaining_before_green": readiness.get("remaining_before_green", ()),
        "autocomplete": True,
        "source_backed_places_enabled": bool(place_status.get("enabled")),
        "live_pattern": map_live_pattern.status(),
        "live_road_intelligence": live_road_intelligence.status(),
        "routing_federation": federation_status,
        "coverage": {
            "current_graph": "Greater London",
            "scope": "greater_london_first_party_slice",
            "wider_coverage_architecture_ready": bool(federation_status.get("ready_for_additional_owned_shards")),
            "wider_coverage_live": False,
        },
        "public_fallback_enabled": False,
        "booking_separate": True,
        "payment_capture": False,
        "dispatch": False,
    })))


@bp.get("/map-intelligence/transit/status")
def map_transit_status():
    from . import local_transit_data

    response = jsonify(local_transit_data.status())
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/map-intelligence/transit/stops")
def map_transit_stops():
    from . import local_transit_data

    if not web_security.PUBLIC_WRITE_LIMITER.allow(
        "transit_stops:" + str(request.remote_addr or "unknown")
    ):
        response = jsonify({"error": {"code": "rate_limited"}})
        response.headers["Cache-Control"] = "no-store"
        return response, 429
    try:
        result = local_transit_data.stops(request.args.get("q", ""))
        response, code = jsonify(result), 200
    except ValueError:
        response, code = jsonify({"error": {"code": "invalid_transit_stop_query"}}), 400
    except RuntimeError:
        response, code = jsonify({"error": {"code": "local_transit_dataset_unavailable"}}), 503
    response.headers["Cache-Control"] = "no-store"
    return response, code


@bp.get("/map-intelligence/route")
def map_intelligence_route():
    origin = " ".join(str(request.args.get("from") or request.args.get("location") or "").strip().split())[:120]
    destination = " ".join(str(request.args.get("to") or "").strip().split())[:120]
    profile = str(request.args.get("profile") or "driving")[:20].strip().casefold()
    if profile in {"transit", "bus", "rail", "train"}:
        response = jsonify({
            "error": {"code": "public_transport_timetable_unavailable"},
            "requested_profile": profile,
            "road_route_substituted": False,
            "timetable_verified": False,
            "fare_verified": False,
            "operator_reference": "https://tfl.gov.uk/plan-a-journey/",
        })
        response.headers["Cache-Control"] = "no-store"
        return response, 503
    from_lat = request.args.get("from_lat")
    from_lon = request.args.get("from_lon")
    coordinate_origin = from_lat is not None or from_lon is not None
    if coordinate_origin and (from_lat is None or from_lon is None):
        return jsonify({"error": {"code": "route_origin_coordinates_incomplete"}}), 400
    if (not coordinate_origin and len(origin) < 2) or len(destination) < 2:
        return jsonify({"error": {"code": "route_places_required"}}), 400
    try:
        if coordinate_origin:
            latitude = float(from_lat)
            longitude = float(from_lon)
            if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                raise ValueError("route_origin_coordinates_invalid")
            start = {"label": "Current position", "latitude": latitude, "longitude": longitude}
            origin = "Current position"
        else:
            start = _route_location(origin)
        end = _route_location(destination)
        coverage = routing_federation.coverage_state(start, end)
        if not coverage["route_expected"]:
            response = jsonify({
                "error": {"code": "outside_current_oap_map_coverage"},
                "coverage": coverage,
                "origin": {"label": origin, "country": start.get("country")},
                "destination": {"label": destination, "country": end.get("country")},
            })
            response.headers["Cache-Control"] = "no-store"
            return response, 422
        result = routing_federation.map_route(start=start, end=end, profile=profile)
    except ValueError as exc:
        return jsonify({"error": {"code": str(exc)[:80]}}), 400
    except (location_intelligence.LocationUnavailable, routing.RoutingUnavailable) as exc:
        return jsonify({"error": {"code": str(exc)[:100] or "map_route_unavailable"}}), 503
    result["roads"] = _road_sequence(result)
    result["live_pattern_reports"] = map_live_pattern.reports(destination)
    live_road_state = live_road_intelligence.route_state(result, destination)
    result["live_road_state"] = live_road_state
    result["base_duration_s"] = result.get("duration_s")
    if live_road_state.get("live_claim_allowed"):
        result["duration_s"] = live_road_state.get("adjusted_duration_s") or result.get("duration_s")
    response = jsonify({
        "route": result,
        "coverage": coverage,
        "origin": {"label": origin, "postcode": start.get("postcode"), "borough": start.get("borough"), "county": start.get("county"), "country": start.get("country"), "latitude": start.get("latitude"), "longitude": start.get("longitude")},
        "destination": {"label": destination, "postcode": end.get("postcode"), "borough": end.get("borough"), "county": end.get("county"), "country": end.get("country"), "latitude": end.get("latitude"), "longitude": end.get("longitude")},
        "operational_dispatch": False,
        "payment_capture": False,
        "hidden_tracking": False,
    })
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/map-intelligence/live-road-state")
def map_intelligence_live_road_state():
    query = request.args.get("q") or request.args.get("location") or ""
    payload = live_road_intelligence.status()
    payload["reports"] = map_live_pattern.reports(query)
    payload["observations"] = live_road_intelligence.observations(query)
    response = jsonify(payload)
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.post("/map-intelligence/movement-observation")
def map_intelligence_movement_observation():
    if not web_security.csrf_valid(request):
        return jsonify({"error": {"code": "csrf_failed"}}), 403
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": {"code": "json_object_required"}}), 400
    try:
        observation = live_road_intelligence.record_observation(
            road=payload.get("road"),
            state=payload.get("state"),
            speed_kph=payload.get("speed_kph"),
            source="consented_oap_device",
        )
    except (TypeError, ValueError) as exc:
        return jsonify({"error": {"code": str(exc)[:80]}}), 400
    response = jsonify({
        "observation": observation,
        "stored_precise_location": False,
        "truth_gated": True,
    })
    response.headers["Cache-Control"] = "no-store"
    return response, 201


@bp.get("/booking")
def booking_entry():
    return redirect("/travel/direct", code=302)


@bp.get("/on-any-place")
@bp.get("/oap-map")
def canonical_on_any_place():
    values = _with_defaults(request.path.rstrip("/"))
    local_map = local_map_intelligence.local_map(
        values.get("location") or values.get("area") or "Mitcham",
        category=values.get("category") or "all",
        start=values.get("from"),
        end=values.get("to"),
        profile=values.get("profile") or "driving",
    )
    response = _no_store(make_response(render_template("local_map.html", local_map=local_map)))
    # Map Intelligence may be embedded only by the same OAP origin inside SMI.
    # Device geolocation remains browser-consent gated and is not persisted here.
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; base-uri 'self'; frame-ancestors 'self'; "
        "form-action 'self'; object-src 'none'; img-src 'self' data: blob:; "
        "media-src 'self' blob:; connect-src 'self'; "
        "style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'"
    )
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=(self), payment=()"
    )
    response.headers["X-OAP-Precise-Location-Stored"] = "false"
    return response


@bp.get("/places")
@bp.get("/spots")
@bp.get("/on-any-route")
@bp.get("/routes")
@bp.get("/on-any-ride")
@bp.get("/ride")
@bp.get("/on-any-drop")
@bp.get("/drop")
@bp.get("/live-pattern")
def quiet_program_aliases():
    values = _with_defaults(request.path.rstrip("/"))
    query = "&".join(f"{key}={value}" for key, value in values.items() if value is not None)
    return redirect("/on-any-place" + (f"?{query}" if query else ""), code=302)
