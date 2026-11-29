from pathlib import Path

from mission_control import mobility_provider_intelligence

ROOT = Path(__file__).resolve().parents[1]
MAP = ROOT / "mission_control" / "templates" / "local_map.html"
NAV = ROOT / "mission_control" / "static" / "oap_map_navigation.js"
CSS = ROOT / "mission_control" / "static" / "oap_map_navigation.css"
ROUTES = ROOT / "mission_control" / "on_any_place_routes.py"


def test_map_screen_is_low_noise_and_map_first():
    page = MAP.read_text(encoding="utf-8")
    assert 'class="map-app"' in page
    assert 'class="search-card"' in page
    assert 'id="turn-card"' in page
    assert 'id="trip-bar"' in page
    assert 'id="details-sheet"' in page
    assert "People Intelligence" not in page
    assert "Route Intelligence" not in page
    assert "ETA Intelligence" not in page
    assert "Live Pattern" not in page
    assert "Source intelligence" not in page
    assert "Master Map Intelligence" not in page
    assert "Manage Certified Merchant listings" not in page
    assert "OAP OS · Map web runtime" not in page


def test_drive_runtime_updates_turns_and_follows_position():
    script = NAV.read_text(encoding="utf-8")
    for marker in (
        "navigator.geolocation.watchPosition",
        "activeStep(progress)",
        "updateTurn(progress)",
        "driveMode",
        "viewCenter=[lastProjected[0],Math.min(610,lastProjected[1]+70)]",
        "setZoom",
        "storesPreciseLocation:false",
        "individualPeopleTracking:false",
        "lowNoise:true",
        "driveFollow:true",
        "progressiveTurnGuidance:true",
    ):
        assert marker in script


def test_noise_heavy_chrome_is_removed():
    css = CSS.read_text(encoding="utf-8")
    for removed in (
        ".intel-strip",
        ".intel-chip",
        ".map-mode-rail",
        ".map-source-drawer",
        ".footer-nav",
    ):
        assert removed not in css
    for kept in (
        ".search-card",
        ".turn-card",
        ".trip-bar",
        ".details-sheet",
        ".vehicle-marker",
    ):
        assert kept in css


def test_map_route_allows_only_same_origin_embedding_and_consented_location():
    source = ROUTES.read_text(encoding="utf-8")
    assert '"X-Frame-Options"] = "SAMEORIGIN"' in source
    assert "frame-ancestors 'self'" in source
    assert '"camera=(), microphone=(), geolocation=(self), payment=()"' in source
    assert '"X-OAP-Precise-Location-Stored"] = "false"' in source


def test_uber_provider_is_fail_closed_without_approval(monkeypatch):
    monkeypatch.delenv("OAP_UBER_API_APPROVED", raising=False)
    monkeypatch.delenv("OAP_UBER_ACCESS_TOKEN", raising=False)
    status = mobility_provider_intelligence.status()
    uber = next(item for item in status["providers"] if item["id"] == "uber")
    assert uber["live_ready"] is False
    result = mobility_provider_intelligence.estimates(
        start_latitude=51.4,
        start_longitude=-0.16,
        end_latitude=51.5,
        end_longitude=-0.08,
    )
    assert result["state"] == "locked"
    assert result["live_ready"] is False
    assert status["component"] == "OAP Adapter · Mobility Intelligence"
    assert status["individual_people_tracking"] is False
    assert status["precise_device_location_stored"] is False


def test_first_party_renderer_has_sparse_road_hierarchy_and_labels():
    page = MAP.read_text(encoding="utf-8")
    css = CSS.read_text(encoding="utf-8")
    assert "labelCount<18" in page
    assert "feature.name" in page
    assert "poly.setAttribute('class',isMajor?'major':isSecondary?'secondary':'local')" in page
    assert ".road-svg polyline.local" in css
    assert ".road-svg polyline.secondary" in css
    assert ".road-svg polyline.major" in css
    assert ".road-label" in css


def test_drive_camera_is_heading_up_without_rotating_controls():
    script = NAV.read_text(encoding="utf-8")
    css = CSS.read_text(encoding="utf-8")
    assert "lastHeading" in script
    assert "perspective(900px) rotateX(22deg)" in script
    assert "if(driveMode)applyView()" in script
    assert "roadsSvg.style.transform=mapTransform" in script
    assert "routeSvg.style.transform=mapTransform" in script
    assert 'body[data-map-mode="drive"] .road-label{opacity:.78' in css
    assert "transform-origin:50% 50%" in css


def test_drive_runtime_has_bounded_off_route_reroute_without_location_storage():
    script = NAV.read_text(encoding="utf-8")
    page = MAP.read_text(encoding="utf-8")
    routes = ROUTES.read_text(encoding="utf-8")

    for marker in (
        "OFF_ROUTE_METERS=80",
        "REROUTE_SAMPLES=3",
        "REROUTE_COOLDOWN_MS=15000",
        "oap-map-reroute-request",
        "offRouteReroute:true",
        "storesPreciseLocation:false",
    ):
        assert marker in script

    assert "from_lat" in page
    assert "from_lon" in page
    assert "cache:'no-store'" in page
    assert "Current position" in routes
    assert "route_origin_coordinates_incomplete" in routes
    assert "route_origin_coordinates_invalid" in routes


def test_reroute_requires_drive_mode_and_sustained_deviation():
    script = NAV.read_text(encoding="utf-8")
    assert "if(!driveMode||!currentRoute||!Number.isFinite(distanceM))return;" in script
    assert "distanceM>OFF_ROUTE_METERS?offRouteSamples+1:0" in script
    assert "offRouteSamples<REROUTE_SAMPLES" in script


def test_map_voice_guidance_is_user_controlled_and_non_persistent():
    script = NAV.read_text(encoding="utf-8")
    page = MAP.read_text(encoding="utf-8")
    assert 'id="voice-toggle"' in page
    assert "voiceEnabled=false" in script
    assert "voiceToggle?.addEventListener('click',()=>setVoice(!voiceEnabled))" in script
    assert "SpeechSynthesisUtterance" in script
    assert "utterance.lang='en-GB'" in script
    assert "voiceTurnGuidance:true" in script
    assert "voiceUserControlled:true" in script
    assert "voiceAudioStored:false" in script
    assert "cancelGuidanceVoice()" in script
    assert "window.addEventListener('pagehide'" in script


def test_map_voice_does_not_open_microphone_or_store_precise_location():
    script = NAV.read_text(encoding="utf-8")
    assert "getUserMedia" not in script
    assert "SpeechRecognition" not in script
    assert "storesPreciseLocation:false" in script
    assert "individualPeopleTracking:false" in script


def test_public_map_uses_allowlisted_public_navigation_assets(client):
    page = client.get("/on-any-place")
    assert page.status_code == 200
    body = page.get_data(as_text=True)
    assert "/map-intelligence/assets/oap_map_navigation.css" in body
    assert "/map-intelligence/assets/oap_map_navigation.js" in body
    assert "/map-intelligence/assets/oap_os_map_bridge.js" in body
    assert 'data-oap-os-map-runtime' not in body
    assert "/mission/static/oap_map_navigation.css" not in body

    css = client.get("/map-intelligence/assets/oap_map_navigation.css")
    js = client.get("/map-intelligence/assets/oap_map_navigation.js")
    bridge = client.get("/map-intelligence/assets/oap_os_map_bridge.js")
    assert css.status_code == 200
    assert js.status_code == 200
    assert bridge.status_code == 200
    assert css.headers["X-Content-Type-Options"] == "nosniff"

    assert client.get("/map-intelligence/assets/mission_control.css").status_code == 404
    assert client.get("/map-intelligence/assets/../views.py").status_code == 404


def test_map_hud_exposes_truth_gated_live_traffic_state():
    page = MAP.read_text(encoding="utf-8")
    css = CSS.read_text(encoding="utf-8")
    assert 'id="traffic-state"' in page
    assert "live_claim_allowed" in page
    assert "reroute_recommended" in page
    assert '#traffic-state[data-live="true"]' in css


def test_map_page_has_server_visible_shell_without_install_service_worker(client):
    page = client.get("/on-any-place")
    assert page.status_code == 200
    body = page.get_data(as_text=True)
    assert 'id="oap-map-critical"' in body
    assert 'id="oap-map-boot"' in body
    assert "On Any Postcode Maps · loading roads" in body
    assert "/assets/oap-os.js" not in body
    assert "oap_luxury.css" not in body
    assert "_oap_install_head.html" not in body


def test_unique_oap_map_door_renders_same_real_map_shell(client):
    page = client.get("/oap-map")
    assert page.status_code == 200
    body = page.get_data(as_text=True)
    assert 'class="map-app"' in body
    assert 'id="roads-svg"' in body
    assert 'id="map-form"' in body
    assert 'id="oap-map-boot"' in body
    assert "/map-intelligence/assets/oap_map_navigation.css" in body


def test_map_runtime_assets_are_versioned_and_revalidated(client):
    page = client.get("/oap-map")
    assert page.status_code == 200
    body = page.get_data(as_text=True)
    assert "oap_map_navigation.css?v=map-runtime-v4" in body
    assert "oap_map_navigation.js?v=map-runtime-v4" in body
    assert "oap_os_map_bridge.js?v=map-runtime-v4" in body

    css = client.get("/map-intelligence/assets/oap_map_navigation.css?v=map-runtime-v4")
    js = client.get("/map-intelligence/assets/oap_map_navigation.js?v=map-runtime-v4")
    assert css.status_code == 200
    assert js.status_code == 200
    assert css.headers["Cache-Control"] == "no-cache, max-age=0, must-revalidate"
    assert js.headers["Cache-Control"] == "no-cache, max-age=0, must-revalidate"


def test_map_render_is_atomic_and_has_no_timeout_fake_ready():
    page = MAP.read_text(encoding="utf-8")

    assert "roadLayer.replaceChildren(staged)" in page
    assert "document.createDocumentFragment()" in page
    assert "setRenderState('stable')" in page
    assert "setRenderState('degraded')" in page
    assert "await loadRoadNetwork(bounds,profile.value)" in page
    assert "if(from.value.trim()&&to.value.trim())route();else loadRoadNetwork(defaultBounds,profile.value)" in page
    assert "setTimeout(clearBoot,5000)" not in page
    assert ".oap-map-boot[hidden]{display:none!important}" in page


def test_route_waits_for_road_context_before_exposing_complete_map():
    page = MAP.read_text(encoding="utf-8")

    assert "svg.hidden=true;setRenderState('loading')" in page
    assert "const roadCount=await loadRoadNetwork(bounds,profile.value)" in page
    assert "svg.hidden=false" in page
    assert "setRenderState(roadCount>0?'stable':'degraded')" in page


def test_route_sets_loading_before_async_fetch_to_prevent_stale_stable_race():
    page = MAP.read_text(encoding="utf-8")
    route = page.split("async function route(options={}){", 1)[1].split(
        "form.addEventListener('submit'", 1
    )[0]

    loading_index = route.index("setRenderState('loading')")
    fetch_index = route.index("fetch('/map-intelligence/route?")
    assert loading_index < fetch_index


def test_clean_oap_map_opens_without_old_route(client):
    response = client.get("/oap-map")
    assert response.status_code == 200
    body = response.get_data(as_text=True)
    assert 'id="map-to" value=""' in body
    assert "London Bridge" not in body.split('id="map-to"', 1)[1].split(">", 1)[0]


def test_clean_map_does_not_auto_route_without_explicit_destination():
    page = MAP.read_text(encoding="utf-8")
    assert "if(from.value.trim()&&to.value.trim())route();else loadRoadNetwork(defaultBounds,profile.value);" in page


def test_route_cancels_previous_fetch_and_blocks_stale_commit():
    page = MAP.read_text(encoding="utf-8")
    assert "routeController=new AbortController();" in page
    assert "if(routeController)routeController.abort();" in page
    assert "signal});" in page
    assert "if(request!==routeRequest)return;" in page


def test_bfcache_restore_without_destination_clears_old_route():
    page = MAP.read_text(encoding="utf-8")
    assert "window.addEventListener('pageshow',event=>" in page
    assert "if(!event.persisted)return;" in page
    assert "if(!params.get('to')){" in page
    assert "window.dispatchEvent(new CustomEvent('oap-map-route-clear'));" in page


def test_route_failure_falls_back_to_real_road_context_and_clears_boot():
    page = MAP.read_text(encoding="utf-8")
    route = page.split("async function route(options={}){", 1)[1].split(
        "form.addEventListener('submit'", 1
    )[0]
    assert "const roadCount=await loadRoadNetwork(defaultBounds,profile.value);" in route
    assert "setRenderState(roadCount>0?'stable':'degraded')" in route
    assert route.count("loadRoadNetwork(defaultBounds,profile.value)") >= 2



def test_map_exposes_travel_and_movement_actions_after_route():
    page = MAP.read_text(encoding="utf-8")
    for marker in (
        'id="movement-actions"',
        'id="map-travel-link"',
        'id="map-movement-link"',
        'id="map-ride-link"',
        'href="/transport/ride/current"',
        "syncMovementLinks",
        "clearMovementLinks",
        "movementActions.hidden=false",
    ):
        assert marker in page


def test_map_carries_route_into_travel_and_movement_links():
    page = MAP.read_text(encoding="utf-8")
    assert "new URLSearchParams({from:a,to:b})" in page
    assert "travelLink.href='/travel?'+params.toString()" in page
    assert "movementLink.href='/movement/workspace?'+params.toString()+'#book-title'" in page
    assert "params.set('service','ride')" in page
    assert "rideLink.href='/movement/workspace?'+params.toString()+'#book-title'" in page
    assert "syncMovementLinks(d.origin?.label||a,d.destination?.label||b)" in page


def test_car_browser_view_is_opt_in_and_never_fakes_gps(client):
    default = client.get("/oap-map")
    car = client.get("/oap-map?view=car")
    assert default.status_code == car.status_code == 200
    assert 'data-car-view="false"' in default.get_data(as_text=True)
    html = car.get_data(as_text=True)
    assert 'data-car-view="true"' in html
    assert 'id="oap-car-hud"' in html
    assert 'id="oap-gps-speed"' in html
    assert 'id="oap-gps-status"' in html
    assert "GPS off · tap locate to enable" in html
    assert "GPS estimate only · no vehicle telemetry" in html
    assert "'&view=car'" in MAP.read_text(encoding="utf-8")
    navigation = NAV.read_text(encoding="utf-8")
    assert "Number.isFinite(speed)&&speed>=0" in navigation
    assert "speed*2.2369362921" in navigation
    assert "navigator.geolocation.watchPosition" in navigation
    assert "startLocation" in navigation
    assert "setDrive(true)" in navigation
    assert "vehicle.setAttribute('visibility','hidden')" in navigation
    assert "const p=currentGeometry[0];placeVehicle" in navigation
    assert "oap-gps-speed" in navigation
    css = CSS.read_text(encoding="utf-8")
    assert 'body[data-car-view="true"] .movement-actions{display:none!important}' in css
    assert "@media(min-width:800px) and (orientation:landscape)" in css
    assert ".oap-ride-embed .oap-car-hud{display:none!important}" in css


def test_public_transport_never_substitutes_road_geometry(client, monkeypatch):
    from mission_control import on_any_place_routes, routing

    def unexpected(*args, **kwargs):
        raise AssertionError("Unverified transit request reached road routing")

    monkeypatch.setattr(on_any_place_routes, "_route_location", unexpected)
    monkeypatch.setattr(routing, "_request_json", unexpected)
    for profile in ("transit", "bus", "rail", "train"):
        response = client.get(
            "/map-intelligence/route",
            query_string={"from": "Mitcham", "to": "Croydon", "profile": profile},
        )
        assert response.status_code == 503
        body = response.get_json()
        assert body["requested_profile"] == profile
        assert body["road_route_substituted"] is False
        assert body["timetable_verified"] is False
        assert body["fare_verified"] is False
        assert body["error"]["code"] == "public_transport_timetable_unavailable"
        assert response.headers["Cache-Control"] == "no-store"


def test_road_profile_rejects_timetable_modes():
    import pytest

    from mission_control import routing

    for profile in ("transit", "bus", "rail", "train"):
        with pytest.raises(routing.RoutingUnavailable, match="public_transport_timetable_unavailable"):
            routing._profile(profile)
    assert routing._profile("driving") == "driving"
    assert routing._profile("walking") == "walking"
    assert routing._profile("cycling") == "cycling"


def test_local_transit_stops_are_read_only_and_truth_gated(client, monkeypatch, tmp_path):
    from mission_control import local_transit_data

    monkeypatch.delenv("OAP_TRANSIT_GTFS_ROOT", raising=False)
    assert client.get("/map-intelligence/transit/stops?q=Mitcham").status_code == 503
    assert local_transit_data.status()["package_present"] is False
    monkeypatch.setenv("OAP_TRANSIT_GTFS_ROOT", str(tmp_path))
    (tmp_path / "stops.txt").write_text(
        "stop_id,stop_name,stop_lat,stop_lon,location_type\\n"
        "a,Mitcham Test Stop,51.4,-0.16,0\\n"
        "b,Mitcham Invalid,NaN,0,0\\n"
        "c,Mitcham Entrance,51.4,-0.16,2\\n"
        "d,Other Stop,51.5,-0.17,0\\n".replace("\\n", "\n"),
        encoding="utf-8",
    )
    response = client.get("/map-intelligence/transit/stops?q=Mitcham")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    result = response.get_json()
    assert result["count"] == 1
    assert result["stops"][0]["stop_id"] == "a"
    assert result["timetable_verified"] is False
    assert result["source_authenticity_verified"] is False
    assert result["stores_user_location"] is False
    assert local_transit_data.status()["routing_ready"] is False
    assert client.get("/map-intelligence/transit/stops?q=a").status_code == 400


def test_local_transit_package_presence_does_not_certify_routing(monkeypatch, tmp_path):
    from mission_control import local_transit_data

    monkeypatch.setenv("OAP_TRANSIT_GTFS_ROOT", str(tmp_path))
    for name in ("stops.txt", "routes.txt", "trips.txt", "stop_times.txt"):
        (tmp_path / name).write_text("unverified", encoding="utf-8")
    state = local_transit_data.status()
    assert state["package_present"] is True
    assert state["routing_ready"] is False
    assert state["source_authenticity_verified"] is False
