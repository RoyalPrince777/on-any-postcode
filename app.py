import hmac
import json
import logging
import os
import sys
import time
import uuid
from urllib import parse as urlparse

from flask import (
    Flask,
    g,
    jsonify,
    make_response,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)

from mission_control import (
    a7_certification,
    approval_service,
    arena_agents,
    arena_intelligence,
    arena_rooms,
    authority,
    carnival_intelligence,
    certification,
    chess,
    connect4,
    dot,
    earth_is_our_turf,
    founder_activation,
    founder_recovery,
    iq_arena,
    judgement,
    languages,
    link_call_audit,
    link_presence,
    link_relationships,
    link_share,
    link_signalling,
    link_turn,
    link_voice,
    link_youth_safety,
    linkup,
    linkup_safety,
    location_intelligence,
    ludo,
    market_supplier_network,
    mtown_persistence,
    neon_auth,
    oware,
    product_store,
    products,
    public_store,
    public_studio_runtime,
    reviews,
    route_empire,
    smi_chat_runtime,
    smi_proof_gate,
    surface_security,
    telemetry,
    web_security,
    workspaces,
)
from mission_control import init_app as _mc_init
from mission_control.agents import validate_agent_registry
from mission_control.database import db_status
from mission_control.organism import validate_architecture

app = Flask(__name__)
REQUEST_LOGGER = logging.getLogger("oap.request")
if not REQUEST_LOGGER.handlers:
    request_log_handler = logging.StreamHandler(sys.stdout)
    request_log_handler.setFormatter(logging.Formatter("%(message)s"))
    REQUEST_LOGGER.addHandler(request_log_handler)
REQUEST_LOGGER.setLevel(logging.INFO)
REQUEST_LOGGER.propagate = False
SESSION_SECRET_CONFIGURED = bool(os.environ.get("OAP_SESSION_SECRET", "").strip())
app.config["SECRET_KEY"] = (
    os.environ.get("OAP_SESSION_SECRET", "").strip() or os.urandom(32)
)
app.config["SESSION_COOKIE_SECURE"] = (
    os.environ.get("OAP_LOCAL_MODE", "false").lower() != "true"
)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["PERMANENT_SESSION_LIFETIME"] = 60 * 60 * 24 * 30
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024

MAX_PUBLIC_RECORDS = 100
FOUNDER_ONLY_PATH_PREFIXES = (
    "/api/infrastructure",
    "/infrastructure",
    "/mission",
    "/my-world",
    "/myworld",
)
CARNIVAL_CONTENT_SECURITY_POLICY = (
    "default-src 'self'; base-uri 'self'; frame-ancestors 'none'; "
    "form-action 'self'; object-src 'none'; img-src 'self' data:; "
    "media-src 'self'; connect-src 'self'; style-src 'self'; "
    "script-src 'self'; frame-src https://www.openstreetmap.org"
)
FOUNDER_ACTIVATED_SESSION_KEY = "oap_founder_activation_completed"
PUBLIC_MY_CARD_SESSION_KEY = "oap_public_my_card"


def _form_text(name, default, max_length):
    value = request.form.get(name, default)
    return str(value).strip()[:max_length]


def _form_secret(name, max_length):
    """Read a bounded secret without silently changing valid whitespace."""

    return str(request.form.get(name, ""))[:max_length]


def _prepend_bounded(records, item):
    records.insert(0, item)
    del records[MAX_PUBLIC_RECORDS:]



def _eiot_service_allowed():
    expected=os.environ.get("OAP_EIOT_SERVICE_KEY","").strip()
    supplied=request.headers.get("X-EIOT-Service-Key","")
    return bool(expected and supplied and hmac.compare_digest(expected,supplied))


@app.post("/internal/eiot/persistence/init")
def eiot_persistence_init():
    if not _eiot_service_allowed():
        return jsonify({"error":"eiot_service_forbidden"}),403
    mtown_persistence.ensure_schema()
    return jsonify({"ok":True,**mtown_persistence.status()})


@app.post("/internal/eiot/persistence/save")
def eiot_persistence_save():
    if not _eiot_service_allowed():
        return jsonify({"error":"eiot_service_forbidden"}),403
    payload=request.get_json(silent=True) or {}
    if not isinstance(payload,dict):
        return jsonify({"error":"invalid_request"}),400
    try:
        result=mtown_persistence.create_save(
            player_ref=payload.get("player_ref"),
            state=payload.get("state"),
        )
    except (TypeError,ValueError,RuntimeError) as exc:
        return jsonify({"error":str(exc)}),400
    return jsonify(result),201


@app.post("/internal/eiot/persistence/reconnect")
def eiot_persistence_reconnect():
    if not _eiot_service_allowed():
        return jsonify({"error":"eiot_service_forbidden"}),403
    payload=request.get_json(silent=True) or {}
    if not isinstance(payload,dict):
        return jsonify({"error":"invalid_request"}),400
    try:
        result=mtown_persistence.load_by_token(token=payload.get("reconnect_token"))
    except (TypeError,ValueError,RuntimeError) as exc:
        return jsonify({"error":str(exc)}),400
    return jsonify(result)


@app.before_request
def _request_observability():
    g.oap_request_id = str(uuid.uuid4())
    g.oap_request_started = time.monotonic()


@app.before_request
def _protect_private_assets():
    if request.endpoint != "mission_control.static":
        return None
    try:
        user = web_security.current_authenticated_user()
    except neon_auth.AuthUnavailable:
        user = None
    if user is not None and web_security.private_authority_allowed(user):
        return None
    response = make_response("", 404)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.context_processor
def _session_security_context():
    return {"oap_csrf_token": web_security.csrf_token()}


@app.after_request
def _security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(self), microphone=(self), geolocation=(), payment=()",
    )
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; base-uri 'self'; frame-ancestors 'none'; "
        "form-action 'self'; object-src 'none'; img-src 'self' data: blob:; "
        "media-src 'self' blob:; connect-src 'self'; "
        "style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'",
    )
    if os.environ.get("RENDER", "").lower() == "true":
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
        )
    response.headers.setdefault("X-OAP-Request-ID", g.get("oap_request_id", ""))
    started = g.get("oap_request_started")
    duration_ms = round((time.monotonic() - started) * 1000, 2) if started else 0
    REQUEST_LOGGER.info(
        json.dumps(
            {
                "event": "http_request",
                "request_id": g.get("oap_request_id"),
                "method": request.method,
                "path": request.path,
                "status": response.status_code,
                "duration_ms": duration_ms,
            },
            separators=(",", ":"),
        )
    )
    telemetry.record_http_request(
        path=str(request.url_rule.rule) if request.url_rule else "unmatched",
        status_code=response.status_code,
        duration_ms=duration_ms,
    )
    if (
        request.path == "/healthz"
        and 200 <= response.status_code < 300
        and os.environ.get(
            "OAP_FOUNDER_FINAL_100_ON_HEALTH", ""
        ).strip() == "1"
    ):
        identity_id = authority.configured_identity()
        try:
            if not identity_id:
                raise RuntimeError(
                    "human_authority_identity_not_configured"
                )
            final = smi_proof_gate.complete_founder_final_protocol(
                identity_id
            )
            REQUEST_LOGGER.info(
                json.dumps(
                    {
                        "event": "oap_founder_final_100",
                        "success": bool(final.get("passed")),
                        "green_gate": bool(final.get("green_gate")),
                        "founder_final": bool(
                            final.get("founder_final")
                        ),
                        "audit_recorded": bool(
                            final.get("audit_recorded")
                        ),
                    },
                    separators=(",", ":"),
                    sort_keys=True,
                )
            )
        except Exception as exc:  # noqa: BLE001 - final gate fails closed.
            REQUEST_LOGGER.error(
                json.dumps(
                    {
                        "event": "oap_founder_final_100",
                        "success": False,
                        "error": type(exc).__name__,
                    },
                    separators=(",", ":"),
                    sort_keys=True,
                )
            )
    if (
        request.path == "/healthz"
        and 200 <= response.status_code < 300
        and os.environ.get("OAP_A6_READINESS_ON_HEALTH", "").strip() == "1"
    ):
        identity_id = authority.configured_identity()
        try:
            if not identity_id:
                raise RuntimeError("human_authority_identity_not_configured")
            evidence_ref = os.environ.get(
                "OAP_A6_INDEPENDENT_EVIDENCE_REF", ""
            ).strip()
            evidence_hash = os.environ.get(
                "OAP_A6_INDEPENDENT_EVIDENCE_HASH", ""
            ).strip()
            evidence_issuer = os.environ.get(
                "OAP_A6_INDEPENDENT_EVIDENCE_ISSUER", ""
            ).strip()
            if not evidence_ref or not evidence_hash or not evidence_issuer:
                raise RuntimeError("a6_independent_evidence_not_configured")
            proof = a7_certification.complete_a6_readiness_protocol(
                identity_id=identity_id,
                independent_evidence_ref=evidence_ref,
                independent_evidence_hash=evidence_hash,
                independent_issuer=evidence_issuer,
            )
            REQUEST_LOGGER.info(
                json.dumps(
                    {
                        "event": "oap_a6_readiness",
                        "success": bool(proof.get("a6_proof_complete")),
                        "already_proven": bool(proof.get("already_proven")),
                        "a6_proof_complete": bool(
                            proof.get("a6_proof_complete")
                        ),
                        "execution_granted": False,
                    },
                    separators=(",", ":"),
                    sort_keys=True,
                )
            )
        except Exception as exc:  # noqa: BLE001 - readiness must fail closed.
            reason = (
                str(exc)[:180]
                if isinstance(exc, (ValueError, PermissionError, RuntimeError))
                else ""
            )
            REQUEST_LOGGER.error(
                json.dumps(
                    {
                        "event": "oap_a6_readiness",
                        "success": False,
                        "execution_granted": False,
                        "error": type(exc).__name__,
                        "reason": reason,
                    },
                    separators=(",", ":"),
                    sort_keys=True,
                )
            )
    return response

signal_posts = []
team_messages = []
flag_counts = {}
# This identity-keyed collection is a deliberate local-development fallback.
# Production My World records are owned by verified UUIDs in Neon Postgres.
profiles = {}

teams = [
    ("A","🇲🇽","Mexico","El Tri","Flag meaning: hope, unity, sacrifice, and ancient identity."),
    ("A","🇿🇦","South Africa","Bafana Bafana","Flag meaning: unity after struggle and many histories joining together."),
    ("A","🇰🇷","South Korea","Taegeuk Warriors","Flag meaning: balance, heaven, earth, water and fire."),
    ("A","🇨🇿","Czechia","Národní tým","Flag meaning: Bohemian colours and historic Czechoslovak identity."),

    ("B","🇨🇦","Canada","The Canucks","Flag meaning: maple leaf, nature, identity, red and white."),
    ("B","🇧🇦","Bosnia and Herzegovina","The Dragons","Flag meaning: Europe, peace, continuity and stars."),
    ("B","🇶🇦","Qatar","The Maroons","Flag meaning: maroon heritage, white peace, nine-point edge."),
    ("B","🇨🇭","Switzerland","The Nati","Flag meaning: unity, neutrality, white cross on red."),

    ("C","🇧🇷","Brazil","Seleção","Flag meaning: nature, wealth, sky, stars, Order and Progress."),
    ("C","🇲🇦","Morocco","Atlas Lions","Flag meaning: courage, heritage, wisdom, peace and tradition."),
    ("C","🇭🇹","Haiti","Les Grenadiers","Flag meaning: unity, sacrifice, liberty and independence."),
    ("C","🏴","Scotland","Tartan Army","Flag meaning: Saint Andrew, loyalty and Scottish identity."),

    ("D","🇺🇸","United States","Stars and Stripes","Flag meaning: states, colonies, courage, purity and justice."),
    ("D","🇵🇾","Paraguay","La Albirroja","Flag meaning: courage, peace, liberty and independence."),
    ("D","🇦🇺","Australia","Socceroos","Flag meaning: history, federation and Southern Cross."),
    ("D","🇹🇷","Türkiye","Crescent-Stars","Flag meaning: Turkish identity, crescent, star and pride."),

    ("E","🇩🇪","Germany","Die Mannschaft","Flag meaning: unity, freedom and democratic identity."),
    ("E","🇨🇼","Curaçao","La Familia Azul","Flag meaning: sea, sky, sun and the island stars."),
    ("E","🇨🇮","Ivory Coast","The Elephants","Flag meaning: land, peace, hope and forests."),
    ("E","🇪🇨","Ecuador","La Tri","Flag meaning: resources, sky, sea and sacrifice."),

    ("F","🇳🇱","Netherlands","Oranje","Flag meaning: Dutch identity with orange football heritage."),
    ("F","🇯🇵","Japan","Samurai Blue","Flag meaning: rising sun and Japanese identity."),
    ("F","🇸🇪","Sweden","Blågult","Flag meaning: blue and yellow national heritage."),
    ("F","🇹🇳","Tunisia","Eagles of Carthage","Flag meaning: sacrifice, peace and cultural identity."),

    ("G","🇧🇪","Belgium","Red Devils","Flag meaning: national colours from Belgian history."),
    ("G","🇪🇬","Egypt","The Pharaohs","Flag meaning: revolution, peace, strength and power."),
    ("G","🇮🇷","Iran","Team Melli","Flag meaning: faith, peace, courage and national identity."),
    ("G","🇳🇿","New Zealand","All Whites","Flag meaning: Southern Cross, history and geography."),

    ("H","🇪🇸","Spain","La Roja","Flag meaning: Spanish kingdoms, unity and heritage."),
    ("H","🇨🇻","Cape Verde","Blue Sharks","Flag meaning: ocean, islands, peace, effort and hope."),
    ("H","🇸🇦","Saudi Arabia","Green Falcons","Flag meaning: faith, strength and justice."),
    ("H","🇺🇾","Uruguay","La Celeste","Flag meaning: historic regions and the Sun of May."),

    ("I","🇫🇷","France","Les Bleus","Flag meaning: liberty, equality and fraternity."),
    ("I","🇸🇳","Senegal","Lions of Teranga","Flag meaning: hope, wealth, sacrifice and unity."),
    ("I","🇮🇶","Iraq","Lions of Mesopotamia","Flag meaning: courage, peace, hope and Arab identity."),
    ("I","🇳🇴","Norway","The Lions","Flag meaning: Nordic identity, freedom and heritage."),

    ("J","🇦🇷","Argentina","La Albiceleste","Flag meaning: sky blue, white and independence."),
    ("J","🇩🇿","Algeria","Desert Foxes","Flag meaning: hope, peace and cultural identity."),
    ("J","🇦🇹","Austria","Das Team","Flag meaning: red-white-red Austrian identity."),
    ("J","🇯🇴","Jordan","The Chivalrous","Flag meaning: Arab heritage, unity and faith."),

    ("K","🇵🇹","Portugal","Seleção das Quinas","Flag meaning: hope, sacrifice, shields and discovery."),
    ("K","🇨🇩","DR Congo","The Leopards","Flag meaning: peace, sacrifice, wealth, hope and unity."),
    ("K","🇺🇿","Uzbekistan","White Wolves","Flag meaning: sky, peace, nature, moon and stars."),
    ("K","🇨🇴","Colombia","Los Cafeteros","Flag meaning: wealth, seas, sky and courage."),

    ("L","🏴","England","Three Lions","Flag meaning: Saint George, bravery and protection."),
    ("L","🇭🇷","Croatia","Vatreni","Flag meaning: Slavic colours and Croatian checkerboard heritage."),
    ("L","🇬🇭","Ghana","Black Stars","Flag meaning: sacrifice, gold, land and African unity."),
    ("L","🇵🇦","Panama","Los Canaleros","Flag meaning: peace, honesty and political balance."),
]

matches = [
    ("FT","11 Jun","A","🇲🇽 Mexico","🇿🇦 South Africa","2-0"),
    ("FT","11 Jun","A","🇰🇷 South Korea","🇨🇿 Czechia","2-1"),
    ("FT","12 Jun","B","🇨🇦 Canada","🇧🇦 Bosnia and Herzegovina","1-1"),
    ("FT","12 Jun","D","🇺🇸 United States","🇵🇾 Paraguay","4-1"),
    ("FT","13 Jun","C","🇧🇷 Brazil","🇲🇦 Morocco","1-1"),
    ("FT","13 Jun","C","🇭🇹 Haiti","🏴 Scotland","0-1"),
    ("FT","14 Jun","D","🇦🇺 Australia","🇹🇷 Türkiye","2-0"),
    ("NEXT","14 Jun","E","🇩🇪 Germany","🇨🇼 Curaçao","13:00"),
    ("NEXT","14 Jun","F","🇳🇱 Netherlands","🇯🇵 Japan","16:00"),
    ("NEXT","17 Jun","L","🏴 England","🇭🇷 Croatia","16:00"),
    ("NEXT","17 Jun","L","🇬🇭 Ghana","🇵🇦 Panama","19:00"),
]

LOCATION_LEVELS = (
    {
        "order": 1,
        "name": "Continent",
        "icon": "🌍",
        "purpose": "Connect every local community to its part of the world.",
    },
    {
        "order": 2,
        "name": "Country",
        "icon": "🏳️",
        "purpose": "National identity, culture, information and shared services.",
    },
    {
        "order": 3,
        "name": "County / Region",
        "icon": "🧭",
        "purpose": "Regional coordination without replacing local ownership.",
    },
    {
        "order": 4,
        "name": "Borough / District",
        "icon": "🏙️",
        "purpose": "The local authority and neighbourhood connection layer.",
    },
    {
        "order": 5,
        "name": "Postcode",
        "icon": "📍",
        "purpose": "The free front door into The Spot and local community life.",
    },
)

# Register read-only Mission Control routes and explicit CLI-only DB commands.
_mc_init(app)


@app.get("/arena/tda-london")
@app.get("/arena/tda-london/")
@app.get("/mission/tda")
def tda_entry():
    return redirect("/mission/tda/")


@app.get("/mission/tda/")
@app.get("/mission/tda/<path:asset>")
def tda_private_game(asset="index.html"):
    """Serve device-local TDA and its recovered retail overlay behind one authority gate.

    The original bundle is never rewritten; its index receives an in-memory
    same-origin script tag AFTER game.js. Denied requests reveal no private data.
    """
    try:
        user = web_security.current_authenticated_user()
    except neon_auth.AuthUnavailable:
        user = None
    if user is None or not web_security.private_authority_allowed(user):
        response = make_response("", 404)
    else:
        from werkzeug.exceptions import NotFound
        allowed = {"index.html", "game.js", "styles.css", "mitcham-map.js",
                   "manifest.webmanifest", "vendor/babylon.js",
                   "movement.js", "map_data.js", "mitcham.js",
                   "physics.js", "ai_city.js", "map_stream.js", "tda_services.js", "tda_mitcham_retail.js",
                   "retail-overlay.js", "mobile-controls.css"}
        if asset not in allowed:
            response = make_response("", 404)
        else:
            root = os.environ.get("OAP_TDA_ASSET_DIR")
            if not root or not os.path.isabs(root):
                response = make_response("", 503)
            else:
                from pathlib import Path

                try:
                    private_root = Path(root).resolve(strict=True)
                    application_root = Path(app.root_path).resolve()
                    if not private_root.is_dir() or private_root.is_relative_to(application_root):
                        response = make_response("", 503)
                    elif asset in {"retail-overlay.js", "mobile-controls.css"}:
                        # The canonical authenticated route serves only bounded first-party overlays.
                        overlay_name = {
                            "retail-overlay.js": "tda_mitcham_retail.js",
                            "mobile-controls.css": "tda_mobile_controls.css",
                        }[asset]
                        response = send_from_directory(
                            os.path.join(app.root_path, "static"),
                            overlay_name,
                            max_age=0,
                        )
                    else:
                        target = private_root / asset
                        if (not target.resolve(strict=True).is_relative_to(private_root)
                            or any(part.is_symlink() for part in
                                   (target, *target.parents)
                                   if part != private_root and part.is_relative_to(private_root))):
                            response = make_response("", 404)
                        else:
                            response = send_from_directory(str(private_root), asset, max_age=0)
                            if asset == "manifest.webmanifest" and response.status_code == 200:
                                import json
                                response.direct_passthrough = False
                                manifest = json.loads(response.get_data(as_text=True))
                                manifest["name"] = "TDA: LONDON — SECTION 12"
                                manifest["short_name"] = "TDA: LONDON"
                                manifest["start_url"] = "/mission/tda/"
                                manifest["scope"] = "/mission/tda/"
                                response.set_data(json.dumps(manifest, ensure_ascii=False))
                                response.headers.pop("ETag", None)
                                response.headers.pop("Last-Modified", None)
                            if asset == "index.html" and response.status_code == 200:
                                # No disk writes, no changing saved controls or gameplay.
                                response.direct_passthrough = False
                                page = response.get_data(as_text=True)
                                marker = '<script src="game.js"></script>'
                                # Majestic loads its own assets sequentially and owns its controls.
                                # Register before the first frame; do not inject legacy control CSS.
                                master_loader = "window.TDA={paused:true" in page and "'tda:ready'" in page and "'game.js'" in page
                                if master_loader and page.count("</head>") == 1:
                                    # Preserve every control and live HUD field; hide redundant labels only.
                                    clean_hud = (
                                        '<style id="tda-clean-hud">'
                                        '#hud > b,#menu-progress{display:none}'
                                        '#game-toast:empty{display:none}'
                                        '</style>'
                                    )
                                    page = page.replace("</head>", clean_hud + "</head>", 1)
                                    page = page.replace('<title>TDA: LONDON</title>',
                                                        '<title>TDA: LONDON — SECTION 12</title>', 1)

                                    bootstrap = (
                                        '<script>window.addEventListener("tda:ready",function(){'
                                        'var s=document.createElement("script");'
                                        's.src="/mission/tda/retail-overlay.js";'
                                        'document.head.appendChild(s);'
                                        '},{once:true});</script>'
                                    )
                                    if bootstrap not in page:
                                        page = page.replace("</head>", bootstrap + "</head>", 1)
                                    response.set_data(page)
                                    response.headers.pop("ETag", None)
                                    response.headers.pop("Last-Modified", None)
                                elif page.count(marker) == 1 and page.count("</body>") == 1:
                                    script = '<script src="/mission/tda/retail-overlay.js"></script>'
                                    styles = '<link rel="stylesheet" href="/mission/tda/mobile-controls.css">'
                                    if script not in page:
                                        page = page.replace("</body>", script + "</body>", 1)
                                    if styles not in page and page.count("</head>") == 1:
                                        page = page.replace("</head>", styles + "</head>", 1)
                                    # Drop a misleading non-functional graphics setting on
                                    # the known original bundle; retain all working buttons.
                                    page = page.replace(
                                        '<label for="quality">Graphics resolution</label>', "", 1
                                    )
                                    response.set_data(page)
                                    response.headers.pop("ETag", None)
                                    response.headers.pop("Last-Modified", None)
                except (NotFound, OSError, RuntimeError):
                    response = make_response("", 404)
    response.headers["Cache-Control"] = "private, no-store"
    return response


@app.get("/assets/oap.css")
def public_stylesheet():
    """Serve shared presentation styles from a product-neutral public URL."""

    return send_from_directory(
        os.path.join(app.root_path, "static"),
        "oap_public.css",
        max_age=3600,
    )


@app.get("/manifest.webmanifest")
def oap_os_manifest():
    """Expose the install contract for the public OAP Operating System shell."""

    response = send_from_directory(
        os.path.join(app.root_path, "static"),
        "manifest.webmanifest",
        mimetype="application/manifest+json",
        max_age=3600,
    )
    response.headers["Cache-Control"] = "public, max-age=3600"
    return response


@app.get("/service-worker.js")
def oap_os_service_worker():
    """Serve the public-only worker at the root scope with prompt updates."""

    response = send_from_directory(
        os.path.join(app.root_path, "static"),
        "oap-os-sw.js",
        mimetype="application/javascript",
        max_age=0,
    )
    response.headers["Cache-Control"] = "no-cache"
    response.headers["Service-Worker-Allowed"] = "/"
    return response


@app.get("/assets/oap-os.js")
def oap_os_install_controller():
    """Serve the bounded browser installation controller."""

    return send_from_directory(
        os.path.join(app.root_path, "static"),
        "oap-os.js",
        mimetype="application/javascript",
        max_age=3600,
    )


@app.get("/assets/oap-music-install.js")
def oap_music_install_controller():
    """Serve the bounded OAP Music browser installation controller."""

    return send_from_directory(
        os.path.join(app.root_path, "static"),
        "oap-music-install.js",
        mimetype="application/javascript",
        max_age=3600,
    )


@app.get("/assets/oap-os-icon-<int:size>.png")
def oap_os_icon(size):
    """Serve only the two reviewed install-icon sizes."""

    if size not in {192, 512}:
        response = make_response("", 404)
        response.headers["Cache-Control"] = "no-store"
        return response
    return send_from_directory(
        os.path.join(app.root_path, "static"),
        f"oap-os-icon-{size}.png",
        mimetype="image/png",
        max_age=86400,
    )


@app.get("/offline")
def oap_os_offline():
    """Return a static public fallback without opening a session or private store."""

    response = send_from_directory(
        os.path.join(app.root_path, "static"),
        "oap-os-offline.html",
        mimetype="text/html",
        max_age=3600,
    )
    response.headers["Cache-Control"] = "public, max-age=3600"
    return response


def _csrf_failure():
    return jsonify(
        error={
            "code": "csrf_failed",
            "message": "The secure session expired. Refresh the page and try again.",
        }
    ), 403


def _rate_failure():
    response = jsonify(
        error={
            "code": "rate_limited",
            "message": "Too many requests. Wait one minute and try again.",
        }
    )
    response.headers["Retry-After"] = "60"
    return response, 429


def _public_write_failure():
    return jsonify(
        error={
            "code": "public_store_unavailable",
            "message": "The durable community store is temporarily unavailable.",
        }
    ), 503


def _local_public_snapshot():
    return {
        "signal_posts": signal_posts,
        "team_messages": team_messages,
        "flag_counts": flag_counts,
        "durable": False,
    }


def _shop_slug(value):
    text = str(value or "").strip().lower()
    slug = "-".join(
        part for part in "".join(
            character if character.isalnum() else " " for character in text
        ).split()
        if part
    )
    return slug[:120] or "shop"


def _load_public_snapshot():
    if not public_store.status()["configured"]:
        return _local_public_snapshot()
    try:
        return public_store.snapshot()
    except public_store.PublicStoreUnavailable:
        app.logger.warning("durable_public_read_failed")
        return _local_public_snapshot()

@app.get("/studio")
def public_studio():
    """Public OAP Studio Intelligence shell; no private SMI authority is exposed."""

    response = make_response(render_template("studio_public.html"))
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response

@app.post("/studio/chat")
def public_studio_chat():
    """Bounded public AI chat; never opens private SMI authority or memory."""

    if not web_security.csrf_valid(request):
        return _csrf_failure()
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return jsonify(error={"code": "invalid_request", "message": "A JSON object is required."}), 400
    client_key = str(request.remote_addr or "anonymous")
    try:
        result = public_studio_runtime.ask(payload.get("message"), rate_key=client_key, history=payload.get("history"))
        response = make_response(jsonify(result))
        response.headers["Cache-Control"] = "no-store"
        return response
    except ValueError:
        return jsonify(error={"code": "invalid_request", "message": "A message is required."}), 400
    except public_studio_runtime.PublicStudioRateLimited:
        response = jsonify(error={"code": "rate_limited", "message": "Too many requests. Wait one minute and try again."})
        response.status_code = 429
        response.headers["Retry-After"] = "60"
        return response
    except public_studio_runtime.PublicStudioUnavailable:
        return jsonify(error={"code": "provider_unavailable", "message": "OAP Studio Intelligence is temporarily unavailable."}), 503



@app.get("/")
def root_front_door():
    return redirect("/world", code=302)


@app.get("/koradaso")
def koradaso_internet_home():
    """First-party KORADASO browser start page; no access or release grants."""
    response = make_response(render_template("koradaso_internet.html"))
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/world")
def home():
    if request.args.get("source") == "oap-os":
        return render_template("world.html")
    public = _load_public_snapshot()
    market_products = []
    featured_shops = []
    if public_store.status()["configured"]:
        try:
            market_products = product_store.list_products()
            for item in market_products:
                item["shop_slug"] = _shop_slug(item.get("seller"))
            seen = set()
            for item in market_products:
                seller = str(item.get("seller") or "").strip()
                if not seller:
                    continue
                slug = _shop_slug(seller)
                if slug in seen:
                    continue
                seen.add(slug)
                featured_shops.append(
                    {
                        "name": seller,
                        "slug": slug,
                        "postcode": item.get("postcode") or "",
                        "borough": item.get("borough") or "",
                    }
                )
                if len(featured_shops) >= 8:
                    break
        except product_store.ProductStoreUnavailable:
            market_products = []
            featured_shops = []
    return render_template(
        "home.html",
        location_levels=LOCATION_LEVELS,
        signal_posts=public["signal_posts"],
        team_messages=public["team_messages"],
        flag_counts=public["flag_counts"],
        public_persistence=public["durable"],
        market_products=market_products[:12],
        featured_shops=featured_shops,
    )


@app.get("/sell")
@web_security.login_required()
def public_sell_front_door():
    return redirect("/the-spot/market?mine=1#sell", code=302)


@app.get("/basket")
def public_basket_front_door():
    return redirect("/the-spot/market#basket", code=302)


@app.get("/orders")
@web_security.login_required()
def public_orders_front_door():
    return redirect("/the-spot/market?mine=1#orders", code=302)


@app.get("/shop/<shop_slug>")
def public_shop(shop_slug):
    products_for_shop = []
    shop_name = ""
    shop_location = ""
    if public_store.status()["configured"]:
        try:
            for item in product_store.list_products():
                seller = str(item.get("seller") or "").strip()
                if _shop_slug(seller) != shop_slug:
                    continue
                shop_name = seller
                shop_location = str(
                    item.get("postcode")
                    or item.get("borough")
                    or item.get("country")
                    or ""
                )
                products_for_shop.append(item)
        except product_store.ProductStoreUnavailable:
            products_for_shop = []
    if not products_for_shop:
        response = make_response(
            render_template(
                "shop.html",
                shop_name="Shop unavailable",
                shop_location="",
                shop_slug=shop_slug,
                shop_products=[],
            ),
            404,
        )
    else:
        response = make_response(
            render_template(
                "shop.html",
                shop_name=shop_name,
                shop_location=shop_location,
                shop_slug=shop_slug,
                shop_products=products_for_shop,
            )
        )
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/sika")
def legacy_sika_front_door():
    return redirect("/pay/bank", code=302)


@app.get("/guardian")
def legacy_guardian_front_door():
    return redirect("/transport/ride", code=302)


@app.get("/settings")
def legacy_settings_front_door():
    return redirect("/enter-my-world?next=/my-world/settings", code=302)


@app.get("/hrm")
def legacy_hrm_front_door():
    return redirect("/enter-my-world?next=/mission", code=302)


@app.get("/status")
def legacy_status_front_door():
    return redirect("/healthz", code=302)


def _world_languages_response():
    """Render only the validated, read-only OAP World learning projection."""

    validation = languages.validate_language_hub()
    if not validation["passed"]:
        response = jsonify(
            error={
                "code": "language_hub_unavailable",
                "message": "World Languages is temporarily unavailable.",
            }
        )
        response.status_code = 503
    else:
        response = make_response(
            render_template(
                "languages.html",
                hub=languages.get_public_language_hub(
                    continent_id=request.args.get("continent"),
                    lesson_id=request.args.get("lesson"),
                    drill_id=request.args.get("drill"),
                ),
            )
        )
    response.headers["Cache-Control"] = "no-store"
    return response


def _carnival_intelligence_response():
    """Render only the validated, source-scoped public event projection."""

    validation = carnival_intelligence.validate_carnival_hub()
    if not validation["passed"]:
        response = jsonify(
            error={
                "code": "carnival_intelligence_unavailable",
                "message": "Carnival Intelligence is temporarily unavailable.",
            }
        )
        response.status_code = 503
    else:
        response = make_response(
            render_template(
                "carnival.html",
                hub=carnival_intelligence.get_public_carnival_hub(),
            )
        )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        CARNIVAL_CONTENT_SECURITY_POLICY
    )
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def _arena_intelligence_response():
    """Render the validated public Arena and its bounded Challenge Engine."""

    validation = arena_intelligence.validate_catalog()
    if not validation["passed"]:
        response = jsonify(
            error={
                "code": "arena_intelligence_unavailable",
                "message": "OAP Arena is temporarily unavailable.",
            }
        )
        response.status_code = 503
    else:
        saved_state = session.get(arena_intelligence.SESSION_KEY)
        recovery_required = False
        if saved_state is not None:
            state_validation = arena_intelligence.validate_session(saved_state)
            if not state_validation["passed"]:
                saved_state = None
                recovery_required = True
        hub = arena_intelligence.get_public_arena_hub(saved_state)
        hub["recovery_required"] = recovery_required
        response = make_response(render_template("arena.html", hub=hub))
    response.headers["Cache-Control"] = "no-store"
    return response


def _arena_json(payload, status_code=200):
    response = make_response(jsonify(payload), status_code)
    response.headers["Cache-Control"] = "no-store"
    return response


def _arena_payload():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise TypeError("invalid_request")
    return payload


def _arena_write_allowed():
    if not web_security.csrf_valid(request):
        return _csrf_failure()
    limiter_key = f"arena:{request.remote_addr or 'unknown'}"
    if not web_security.PUBLIC_WRITE_LIMITER.allow(limiter_key):
        return _rate_failure()
    return None


def _arena_error(exc):
    code = str(exc) or "arena_request_invalid"
    session_error = code.startswith("arena_session_") or code in {
        "arena_checkpoint_invalid",
        "arena_receipt_chain_invalid",
    }
    return _arena_json({"error": {"code": code}}, 409 if session_error else 400)


@app.get("/languages")
@app.get("/world/languages")
def world_languages():
    """Open the phase-one public language-learning hub."""

    return _world_languages_response()


@app.get("/carnival")
@app.get("/world/carnival")
def world_carnival():
    """Open the read-only OAP Culture/Event Carnival hub."""

    return _carnival_intelligence_response()


@app.get("/arena")
@app.get("/world/arena")
def world_arena():
    """Open the bounded first-party OAP Arena Challenge Engine."""

    return _arena_intelligence_response()


@app.get("/arena/earth-is-our-turf")
def earth_is_our_turf_page():
    state = session.get(earth_is_our_turf.SESSION_KEY)
    if state is None:
        state = earth_is_our_turf.new_world()
        session[earth_is_our_turf.SESSION_KEY] = state
        session.modified = True
    try:
        world = earth_is_our_turf.public_state(state)
    except ValueError:
        state = earth_is_our_turf.new_world()
        session[earth_is_our_turf.SESSION_KEY] = state
        session.modified = True
        world = earth_is_our_turf.public_state(state)
    response = make_response(render_template("earth_is_our_turf.html", world=world))
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/arena/earth-is-our-turf/action")
def earth_is_our_turf_action():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        state = session.get(earth_is_our_turf.SESSION_KEY)
        if state is None:
            state = earth_is_our_turf.new_world()
        state = earth_is_our_turf.action(
            state,
            command=payload.get("command"),
            target=payload.get("target"),
            mode=payload.get("mode"),
            distance=payload.get("distance"),
        )
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[earth_is_our_turf.SESSION_KEY] = state
    session.modified = True
    return _arena_json(earth_is_our_turf.public_state(state))


@app.get("/arena/agents")
def arena_agents_catalogue():
    return _arena_json(arena_agents.catalogue())


@app.post("/arena/connect4/agent-move")
def connect4_agent_move():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        if session.get("oap_connect4_mode") != "agent":
            raise ValueError("connect4_agent_mode_required")
        state = session.get(connect4.SESSION_KEY)
        view = connect4.public_state(state)
        if view.get("status") != "active":
            raise ValueError("connect4_agent_game_not_active")
        agent = arena_agents.choose_agent("connect4", session.get("oap_connect4_agent"))
        if payload.get("agent_key") not in {None, agent["key"]}:
            raise ValueError("connect4_agent_identity_locked")
        if view.get("current_player_id") != "p2":
            raise ValueError("connect4_agent_not_turn")
        column = arena_agents.connect4_column(
            view.get("board"),
            agent_piece=2,
            human_piece=1,
            difficulty=payload.get("difficulty", "standard"),
        )
        state = connect4.drop(
            state,
            column=column,
            request_id=payload.get("request_id"),
        )
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[connect4.SESSION_KEY] = state
    session.modified = True
    result = connect4.public_state(state)
    result["agent"] = agent
    result["agent_column"] = column
    return _arena_json(result)


@app.post("/arena/rooms/create")
def arena_room_create():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        result = arena_rooms.create_room(
            game_key=payload.get("game_key"),
            host_name=payload.get("host_name"),
            capacity=payload.get("capacity", 2),
        )
    except (TypeError, ValueError, arena_rooms.ArenaRoomUnavailable) as exc:
        return _arena_error(exc)
    return _arena_json(result, 201)


@app.post("/arena/rooms/matchmake")
def arena_room_matchmake():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        result = arena_rooms.matchmake(
            game_key=payload.get("game_key"),
            display_name=payload.get("display_name"),
        )
    except (TypeError, ValueError, arena_rooms.ArenaRoomUnavailable) as exc:
        return _arena_error(exc)
    return _arena_json(result, 201)


@app.post("/arena/rooms/join")
def arena_room_join():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        result = arena_rooms.join_room(
            room_code=payload.get("room_code"),
            display_name=payload.get("display_name"),
        )
    except (TypeError, ValueError, arena_rooms.ArenaRoomUnavailable) as exc:
        return _arena_error(exc)
    return _arena_json(result, 201)


@app.post("/arena/rooms/state")
def arena_room_state():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        result = arena_rooms.room_state(
            room_id=payload.get("room_id"),
            reconnect_token=payload.get("reconnect_token"),
        )
    except (TypeError, ValueError, arena_rooms.ArenaRoomUnavailable) as exc:
        return _arena_error(exc)
    return _arena_json(result)


@app.post("/arena/rooms/state/update")
def arena_room_state_update():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        result = arena_rooms.update_game_state(
            room_id=payload.get("room_id"),
            reconnect_token=payload.get("reconnect_token"),
            expected_revision=payload.get("expected_revision"),
            game_state=payload.get("game_state"),
            request_id=payload.get("request_id"),
        )
    except (TypeError, ValueError, arena_rooms.ArenaRoomUnavailable) as exc:
        return _arena_error(exc)
    return _arena_json(result)


@app.get("/arena/connect4/room")
def arena_connect4_room_page():
    response = make_response(
        render_template("arena_connect4_room.html", csrf_token=web_security.csrf_token())
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/arena/dot/room")
def arena_dot_room_page():
    response = make_response(
        render_template("arena_dot_room.html", csrf_token=web_security.csrf_token())
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/arena/chess/room")
def arena_chess_room_page():
    response = make_response(
        render_template("arena_chess_room.html", csrf_token=web_security.csrf_token())
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/arena/ludo/room")
def arena_ludo_room_page():
    response = make_response(
        render_template("arena_ludo_room.html", csrf_token=web_security.csrf_token())
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/arena/oware/room")
def arena_oware_room_page():
    response = make_response(
        render_template("arena_oware_room.html", csrf_token=web_security.csrf_token())
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/arena/iq/room")
def arena_iq_room_page():
    response = make_response(
        render_template("arena_iq_room.html", csrf_token=web_security.csrf_token())
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/arena/route-empire/room")
def arena_route_empire_room_page():
    response = make_response(
        render_template("arena_route_empire_room.html", csrf_token=web_security.csrf_token())
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.post("/arena/rooms/dot/action")
def arena_room_dot_action():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        result = arena_rooms.dot_action(
            room_id=payload.get("room_id"),
            reconnect_token=payload.get("reconnect_token"),
            expected_revision=payload.get("expected_revision"),
            request_id=payload.get("request_id"),
            action=payload.get("action"),
            a=payload.get("a"),
            b=payload.get("b"),
        )
    except (TypeError, ValueError, arena_rooms.ArenaRoomUnavailable) as exc:
        return _arena_error(exc)
    return _arena_json(result)


@app.post("/arena/rooms/chess/action")
def arena_room_chess_action():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        result = arena_rooms.chess_action(
            room_id=payload.get("room_id"),
            reconnect_token=payload.get("reconnect_token"),
            expected_revision=payload.get("expected_revision"),
            request_id=payload.get("request_id"),
            action=payload.get("action"),
            source=payload.get("source"),
            target=payload.get("target"),
            promotion=payload.get("promotion"),
        )
    except (TypeError, ValueError, arena_rooms.ArenaRoomUnavailable) as exc:
        return _arena_error(exc)
    return _arena_json(result)


@app.post("/arena/rooms/ludo/action")
def arena_room_ludo_action():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        result = arena_rooms.ludo_action(
            room_id=payload.get("room_id"),
            reconnect_token=payload.get("reconnect_token"),
            expected_revision=payload.get("expected_revision"),
            request_id=payload.get("request_id"),
            action=payload.get("action"),
            piece_id=payload.get("piece_id"),
        )
    except (TypeError, ValueError, arena_rooms.ArenaRoomUnavailable) as exc:
        return _arena_error(exc)
    return _arena_json(result)


@app.post("/arena/rooms/oware/action")
def arena_room_oware_action():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        result = arena_rooms.oware_action(
            room_id=payload.get("room_id"),
            reconnect_token=payload.get("reconnect_token"),
            expected_revision=payload.get("expected_revision"),
            request_id=payload.get("request_id"),
            action=payload.get("action"),
            pit=payload.get("pit"),
        )
    except (TypeError, ValueError, arena_rooms.ArenaRoomUnavailable) as exc:
        return _arena_error(exc)
    return _arena_json(result)


@app.post("/arena/rooms/iq/action")
def arena_room_iq_action():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        result = arena_rooms.iq_action(
            room_id=payload.get("room_id"),
            reconnect_token=payload.get("reconnect_token"),
            expected_revision=payload.get("expected_revision"),
            request_id=payload.get("request_id"),
            action=payload.get("action"),
            choice_id=payload.get("choice_id"),
        )
    except (TypeError, ValueError, arena_rooms.ArenaRoomUnavailable) as exc:
        return _arena_error(exc)
    return _arena_json(result)


@app.post("/arena/rooms/route-empire/action")
def arena_room_route_empire_action():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        result = arena_rooms.route_empire_action(
            room_id=payload.get("room_id"),
            reconnect_token=payload.get("reconnect_token"),
            expected_revision=payload.get("expected_revision"),
            request_id=payload.get("request_id"),
            action=payload.get("action"),
            node_id=payload.get("node_id"),
            target_node_id=payload.get("target_node_id"),
        )
    except (TypeError, ValueError, arena_rooms.ArenaRoomUnavailable) as exc:
        return _arena_error(exc)
    return _arena_json(result)


@app.post("/arena/rooms/connect4/action")
def arena_room_connect4_action():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        result = arena_rooms.connect4_action(
            room_id=payload.get("room_id"),
            reconnect_token=payload.get("reconnect_token"),
            expected_revision=payload.get("expected_revision"),
            request_id=payload.get("request_id"),
            action=payload.get("action"),
            column=payload.get("column"),
        )
    except (TypeError, ValueError, arena_rooms.ArenaRoomUnavailable) as exc:
        return _arena_error(exc)
    return _arena_json(result)


@app.post("/arena/session/start")
def arena_session_start():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        _arena_payload()
        state = arena_intelligence.new_session()
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[arena_intelligence.SESSION_KEY] = state
    session.modified = True
    return _arena_json(arena_intelligence.public_state(state), 201)


@app.post("/arena/session/answer")
def arena_session_answer():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        state, result = arena_intelligence.answer(
            session.get(arena_intelligence.SESSION_KEY),
            question_id=payload.get("question_id"),
            choice_id=payload.get("choice_id"),
            request_id=payload.get("request_id"),
        )
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[arena_intelligence.SESSION_KEY] = state
    session.modified = True
    return _arena_json(result)


def _arena_transition(action):
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        state, result = arena_intelligence.transition(
            session.get(arena_intelligence.SESSION_KEY),
            action=action,
            request_id=payload.get("request_id"),
        )
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[arena_intelligence.SESSION_KEY] = state
    session.modified = True
    return _arena_json(result)


@app.post("/arena/session/pause")
def arena_session_pause():
    return _arena_transition("pause")


@app.post("/arena/session/resume")
def arena_session_resume():
    return _arena_transition("resume")


@app.post("/arena/session/stop")
def arena_session_stop():
    return _arena_transition("stop")


@app.post("/arena/session/recover")
def arena_session_recover():
    """Replace a stopped or invalid session with a new bounded session."""

    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        _arena_payload()
        state = arena_intelligence.new_session()
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[arena_intelligence.SESSION_KEY] = state
    session.modified = True
    result = arena_intelligence.public_state(state)
    result["recovered"] = True
    return _arena_json(result, 201)


@app.get("/arena/ludo")
def ludo_page():
    response = make_response(render_template("ludo.html", csrf_token=web_security.csrf_token()))
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/arena/ludo/start")
def ludo_start():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        state = ludo.new_game(payload.get("players"))
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[ludo.SESSION_KEY] = state
    session.modified = True
    return _arena_json(ludo.public_state(state), 201)


@app.post("/arena/ludo/roll")
def ludo_roll():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        state = ludo.roll(
            session.get(ludo.SESSION_KEY),
            request_id=payload.get("request_id"),
        )
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[ludo.SESSION_KEY] = state
    session.modified = True
    return _arena_json(ludo.public_state(state))


@app.post("/arena/ludo/move")
def ludo_move():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        state = ludo.move(
            session.get(ludo.SESSION_KEY),
            piece_id=payload.get("piece_id"),
            request_id=payload.get("request_id"),
        )
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[ludo.SESSION_KEY] = state
    session.modified = True
    return _arena_json(ludo.public_state(state))


@app.post("/arena/ludo/stop")
def ludo_stop():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        state = ludo.stop(session.get(ludo.SESSION_KEY), request_id=payload.get("request_id"))
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[ludo.SESSION_KEY] = state
    session.modified = True
    return _arena_json(ludo.public_state(state))


@app.get("/arena/oware")
def oware_page():
    response = make_response(
        render_template("oware.html", csrf_token=web_security.csrf_token())
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/arena/oware/start")
def oware_start():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        state = oware.new_game(payload.get("players"))
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[oware.SESSION_KEY] = state
    session.modified = True
    return _arena_json(oware.public_state(state), 201)


@app.post("/arena/oware/move")
def oware_move():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        state = oware.move(
            session.get(oware.SESSION_KEY),
            pit=payload.get("pit"),
            request_id=payload.get("request_id"),
        )
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[oware.SESSION_KEY] = state
    session.modified = True
    return _arena_json(oware.public_state(state))


@app.post("/arena/oware/stop")
def oware_stop():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        state = oware.stop(
            session.get(oware.SESSION_KEY),
            request_id=payload.get("request_id"),
        )
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[oware.SESSION_KEY] = state
    session.modified = True
    return _arena_json(oware.public_state(state))


@app.get("/arena/chess")
def chess_page():
    response = make_response(render_template("chess.html", csrf_token=web_security.csrf_token()))
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/arena/chess/start")
def chess_start():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        _arena_payload()
        state = chess.new_game()
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[chess.SESSION_KEY] = state
    session.modified = True
    return _arena_json(chess.public_state(state), 201)


@app.post("/arena/chess/move")
def chess_move():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        state = chess.move(
            session.get(chess.SESSION_KEY),
            source=payload.get("source"),
            target=payload.get("target"),
            promotion=payload.get("promotion"),
            request_id=payload.get("request_id"),
        )
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[chess.SESSION_KEY] = state
    session.modified = True
    return _arena_json(chess.public_state(state))


@app.post("/arena/chess/resign")
def chess_resign():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        state = chess.resign(
            session.get(chess.SESSION_KEY),
            request_id=payload.get("request_id"),
        )
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[chess.SESSION_KEY] = state
    session.modified = True
    return _arena_json(chess.public_state(state))


@app.post("/arena/chess/stop")
def chess_stop():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        state = chess.stop(session.get(chess.SESSION_KEY), request_id=payload.get("request_id"))
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[chess.SESSION_KEY] = state
    session.modified = True
    return _arena_json(chess.public_state(state))


@app.get("/arena/dot")
def dot_page():
    response = make_response(render_template("dot.html", csrf_token=web_security.csrf_token()))
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/arena/dot/start")
def dot_start():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        _arena_payload()
        state = dot.new_game()
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[dot.SESSION_KEY] = state
    session.modified = True
    return _arena_json(dot.public_state(state), 201)


@app.post("/arena/dot/draw")
def dot_draw():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        state = dot.draw(session.get(dot.SESSION_KEY), a=payload.get("a"), b=payload.get("b"), request_id=payload.get("request_id"))
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[dot.SESSION_KEY] = state
    session.modified = True
    return _arena_json(dot.public_state(state))


@app.post("/arena/dot/stop")
def dot_stop():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        state = dot.stop(session.get(dot.SESSION_KEY), request_id=payload.get("request_id"))
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[dot.SESSION_KEY] = state
    session.modified = True
    return _arena_json(dot.public_state(state))


@app.get("/arena/connect4")
def connect4_page():
    response = make_response(
        render_template("connect4.html", csrf_token=web_security.csrf_token())
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/arena/connect4/start")
def connect4_start():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        mode = str(payload.get("opponent_mode") or "human")
        if mode not in {"human", "agent"}:
            raise ValueError("connect4_opponent_mode_invalid")
        if mode == "agent":
            selected = arena_agents.choose_agent("connect4", payload.get("agent_key"))
            player_two = selected["name"]
        else:
            player_two = payload.get("player_two")
        state = connect4.new_game(payload.get("player_one"), player_two)
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[connect4.SESSION_KEY] = state
    session["oap_connect4_mode"] = mode
    session["oap_connect4_agent"] = selected["key"] if mode == "agent" else None
    session.modified = True
    return _arena_json(connect4.public_state(state), 201)


@app.post("/arena/connect4/drop")
def connect4_drop():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        if session.get("oap_connect4_mode") == "agent":
            current = connect4.public_state(session.get(connect4.SESSION_KEY))
            if current.get("current_player_id") != "p1":
                raise ValueError("connect4_agent_turn_reserved")
        state = connect4.drop(
            session.get(connect4.SESSION_KEY),
            column=payload.get("column"),
            request_id=payload.get("request_id"),
        )
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[connect4.SESSION_KEY] = state
    session.modified = True
    return _arena_json(connect4.public_state(state))


@app.post("/arena/connect4/resign")
def connect4_resign():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        state = connect4.resign(
            session.get(connect4.SESSION_KEY),
            request_id=payload.get("request_id"),
        )
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[connect4.SESSION_KEY] = state
    session.modified = True
    return _arena_json(connect4.public_state(state))


@app.post("/arena/connect4/stop")
def connect4_stop():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        state = connect4.stop(
            session.get(connect4.SESSION_KEY),
            request_id=payload.get("request_id"),
        )
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[connect4.SESSION_KEY] = state
    session.modified = True
    return _arena_json(connect4.public_state(state))


@app.get("/arena/iq")
def iq_arena_page():
    """Open the bounded first-party IQ Arena skill challenge."""

    response = make_response(
        render_template(
            "iq_arena.html",
            csrf_token=web_security.csrf_token(),
        )
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/arena/iq/start")
def iq_arena_start():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        _arena_payload()
        state = iq_arena.new_session()
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[iq_arena.SESSION_KEY] = state
    session.modified = True
    return _arena_json(iq_arena.public_state(state), 201)


@app.post("/arena/iq/answer")
def iq_arena_answer():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        state = iq_arena.answer(
            session.get(iq_arena.SESSION_KEY),
            question_id=payload.get("question_id"),
            choice_id=payload.get("choice_id"),
            request_id=payload.get("request_id"),
        )
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[iq_arena.SESSION_KEY] = state
    session.modified = True
    return _arena_json(iq_arena.public_state(state))


@app.post("/arena/iq/stop")
def iq_arena_stop():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        state = iq_arena.stop(
            session.get(iq_arena.SESSION_KEY),
            request_id=payload.get("request_id"),
        )
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[iq_arena.SESSION_KEY] = state
    session.modified = True
    return _arena_json(iq_arena.public_state(state))


@app.get("/arena/route-empire")
def route_empire_page():
    """Open the bounded first-party Route Empire v1 browser surface."""

    response = make_response(
        render_template(
            "route_empire.html",
            csrf_token=web_security.csrf_token(),
        )
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/arena/route-empire/start")
def route_empire_start():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        state = route_empire.new_game(
            location=payload.get("location"),
            players=payload.get("players"),
        )
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[route_empire.SESSION_KEY] = state
    session.modified = True
    return _arena_json(route_empire.public_state(state), 201)


@app.get("/arena/route-empire/state")
def route_empire_state():
    state = session.get(route_empire.SESSION_KEY)
    try:
        return _arena_json(route_empire.public_state(state))
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)


@app.post("/arena/route-empire/action")
def route_empire_action():
    denied = _arena_write_allowed()
    if denied is not None:
        return denied
    try:
        payload = _arena_payload()
        state = route_empire.action(
            session.get(route_empire.SESSION_KEY),
            action=payload.get("action"),
            request_id=payload.get("request_id"),
            node_id=payload.get("node_id"),
            target_node_id=payload.get("target_node_id"),
        )
    except (TypeError, ValueError) as exc:
        return _arena_error(exc)
    session[route_empire.SESSION_KEY] = state
    session.modified = True
    return _arena_json(route_empire.public_state(state))


@app.get("/world-cup")
def world_cup():
    """Preserve football inside Culture instead of using it as OAP World."""

    public = _load_public_snapshot()
    response = make_response(
        render_template(
            "world_cup.html",
            teams=teams,
            matches=matches,
            team_messages=public["team_messages"],
            flag_counts=public["flag_counts"],
        )
    )
    response.headers["Cache-Control"] = "no-store"
    return response


def _safe_next(value: object, default: str = "/my-world") -> str:
    candidate = str(value or "").strip()
    decoded = urlparse.unquote(candidate)
    parsed = urlparse.urlsplit(candidate)
    if (
        not candidate.startswith("/")
        or candidate.startswith("//")
        or decoded.startswith("//")
        or "\\" in decoded
        or bool(parsed.scheme)
        or bool(parsed.netloc)
        or "\r" in candidate
        or "\n" in candidate
        or len(candidate) > 500
    ):
        return default
    return candidate


def _safe_library_next(value: object) -> str:
    """Keep public member sign-in scoped to the working Food Book."""

    candidate = _safe_next(value, default="/library/food-book")
    path = urlparse.urlsplit(candidate).path.rstrip("/") or "/"
    if path != "/library/food-book":
        return "/library/food-book"
    return candidate


def _founder_only_path(value: object) -> bool:
    """Classify only explicit private-control destinations as Founder-only."""

    candidate = _safe_next(value)
    path = urlparse.urlsplit(candidate).path.rstrip("/") or "/"
    return any(
        path == prefix or path.startswith(f"{prefix}/")
        for prefix in FOUNDER_ONLY_PATH_PREFIXES
    )


def _auth_page_response(
    *,
    status_code: int = 200,
    error: str | None = None,
    notice: str | None = None,
    next_path: str = "/my-world",
):
    founder_only = _founder_only_path(next_path)
    local_founder_ready = founder_only and neon_auth.local_founder_ready()
    auth_ready = (
        local_founder_ready
        or (
            neon_auth.status()["valid"]
            and (
                not founder_only
                or bool(neon_auth.configured_founder_email())
            )
        )
    )
    response = make_response(
        render_template(
            "auth.html",
            auth_configured=auth_ready,
            auth_error=error,
            auth_notice=notice,
            next_path=_safe_next(next_path),
            founder_only=founder_only,
            library_auth_lane=request.endpoint
            in {"library_auth_page", "library_auth_sign_in"},
        ),
        status_code,
    )
    response.headers["Cache-Control"] = "no-store"
    return response


def _founder_activation_response(
    *, status_code: int = 200, error: str | None = None
):
    response = make_response(
        render_template("founder_activation.html", activation_error=error),
        status_code,
    )
    response.headers["Cache-Control"] = "no-store"
    return response


def _founder_activation_closed(status_code: int = 404):
    response = make_response("", status_code)
    response.headers["Cache-Control"] = "no-store"
    return response


def _auth_rate_key(scope: str = "sign-in") -> str:
    return f"auth:{scope}:{request.remote_addr or 'unknown'}"


def _apply_auth_cookies(response, set_cookie_headers) -> bool:
    app_cookie_name = str(app.config.get("SESSION_COOKIE_NAME", "session"))
    upstream_names = neon_auth.cookie_names(set_cookie_headers)
    safe_names = tuple(name for name in upstream_names if name != app_cookie_name)
    if not safe_names:
        return False

    session.clear()
    session[neon_auth.AUTH_COOKIE_NAMES_SESSION_KEY] = list(safe_names)
    session.permanent = True
    for header in set_cookie_headers:
        scoped = neon_auth.scoped_set_cookie(header)
        name = header.split("=", 1)[0].strip()
        if scoped and name in safe_names:
            response.headers.add("Set-Cookie", scoped)
    return True


def _auth_page_for(next_path: str):
    founder_only = _founder_only_path(next_path)
    error = None
    user = None
    try:
        user = web_security.current_authenticated_user()
        if user is not None:
            if not founder_only or web_security.private_authority_allowed(user):
                return redirect(next_path)
            error = "This signed-in account cannot open the private Founder space."
    except neon_auth.AuthUnavailable:
        pass
    if (
        user is None
        and founder_only
        and surface_security.gateway_authorized()
        and founder_recovery.configured()
        and not _platform_health_snapshot()["ready"]
    ):
        response = redirect(
            url_for("founder_recovery.recover_founder", next=next_path)
        )
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-OAP-Founder-Lane"] = "recovery"
        return response
    if request.args.get("auth_error") == "unavailable":
        error = "Secure identity verification is temporarily unavailable."
    notice = None
    if session.pop(FOUNDER_ACTIVATED_SESSION_KEY, False):
        notice = (
            "Founder identity activated. Sign in with the private password "
            "you just chose."
        )
    return _auth_page_response(error=error, notice=notice, next_path=next_path)


@app.get("/auth")
@app.get("/enter-my-world")
def auth_page():
    return _auth_page_for(_safe_next(request.args.get("next")))


@app.get("/library/sign-in")
def library_auth_page():
    """Render member sign-in on the public origin without exposing Founder auth."""

    return _auth_page_for(_safe_library_next(request.args.get("next")))


def _my_card_create_response(
    *, status_code: int = 200, error: str | None = None
):
    response = make_response(
        render_template(
            "my_card_create.html",
            auth_configured=neon_auth.status()["valid"],
            create_error=error,
        ),
        status_code,
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/my-card/create")
def my_card_create_page():
    """Open free public member creation without exposing private Link Up data."""

    try:
        if web_security.current_authenticated_user() is not None:
            return redirect(url_for("my_card_page"))
    except neon_auth.AuthUnavailable:
        pass
    if isinstance(session.get(PUBLIC_MY_CARD_SESSION_KEY), dict):
        return redirect(url_for("my_card_page"))
    return _my_card_create_response()


@app.post("/my-card/create")
def my_card_create():
    """Create a first-party My Card identity through the managed auth boundary."""

    if not web_security.csrf_valid(request):
        return _my_card_create_response(
            status_code=403,
            error="The secure session expired. Refresh and try again.",
        )
    rate_key = _auth_rate_key("my-card-create")
    if not web_security.AUTH_BURST_LIMITER.allow(rate_key):
        return _my_card_create_response(
            status_code=429,
            error="Too many attempts. Wait five minutes and try again.",
        )

    name = _form_text("name", "", 120)
    email = _form_text("email", "", 320).casefold()
    password = _form_secret("password", 129)
    confirmation = _form_secret("password_confirmation", 129)
    accepted = request.form.get("accept_private_actions") == "yes"
    if len(name) < 2:
        return _my_card_create_response(
            status_code=400, error="Enter the name to show on your My Card."
        )
    if email and ("@" not in email or email.startswith("@") or email.endswith("@")):
        return _my_card_create_response(
            status_code=400, error="Enter a valid email address or leave it blank."
        )
    if password != confirmation:
        return _my_card_create_response(
            status_code=400, error="The two password entries do not match."
        )
    if password and (len(password) < 12 or len(password) > 128 or not password.strip()):
        return _my_card_create_response(
            status_code=400,
            error="If you set a password, use between 12 and 128 characters.",
        )
    if not accepted:
        return _my_card_create_response(
            status_code=400,
            error="Confirm the My Card privacy and private-action boundary.",
        )

    if not password:
        if email:
            return _my_card_create_response(
                status_code=400,
                error="To keep email private, either set a password or leave email blank.",
            )
        identity_id = str(uuid.uuid4())
        session[PUBLIC_MY_CARD_SESSION_KEY] = {
            "identity_id": identity_id,
            "card_id": product_store.member_card_id(identity_id),
            "display_name": name,
            "username": "",
            "postcode": "",
            "borough": "",
            "country": "",
            "credentialed": False,
        }
        session.permanent = True
        return redirect(url_for("my_card_page"))

    try:
        result = neon_auth.sign_up(name, email, password)
    except ValueError:
        return _my_card_create_response(
            status_code=403, error="That identity cannot be created here."
        )
    except neon_auth.AuthUnavailable:
        return _my_card_create_response(
            status_code=503,
            error="My Card creation is temporarily unavailable.",
        )
    if neon_auth.temporarily_unavailable(result):
        return _my_card_create_response(
            status_code=503,
            error="My Card creation is temporarily unavailable.",
        )
    if not neon_auth.successful(result):
        return _my_card_create_response(
            status_code=400,
            error="My Card could not be created. Check the details or sign in if the email is already registered.",
        )

    web_security.AUTH_BURST_LIMITER.reset_key(rate_key)
    session.pop(PUBLIC_MY_CARD_SESSION_KEY, None)
    response = redirect(url_for("my_card_page"))
    if not _apply_auth_cookies(response, result.set_cookie_headers):
        return _auth_page_response(
            status_code=200,
            notice="My Card was created. Sign in securely to open it.",
            next_path="/linkup",
        )
    return response


@app.get("/my-card")
def my_card_page():
    """Open the user's first-party My Card hub."""

    user = None
    try:
        user = web_security.current_authenticated_user()
    except neon_auth.AuthUnavailable:
        user = None

    my_card = None
    contacts = []
    if user:
        identity_id = str(user["id"])
        my_card = {
            "identity_id": identity_id,
            "card_id": product_store.member_card_id(identity_id),
            "display_name": str(user["name"]),
            "username": "",
            "postcode": "",
            "borough": "",
            "country": "",
            "credentialed": True,
        }
        if public_store.status()["configured"]:
            try:
                public_store.ensure_authenticated_user(
                    identity_id,
                    email=str(user["email"]),
                    display_name=str(user["name"]),
                )
                dashboard = product_store.linkup_dashboard(identity_id) or {}
                if dashboard.get("my_card"):
                    my_card.update(dashboard["my_card"])
                people = {
                    str(person.get("identity_id")): person
                    for person in dashboard.get("directory", [])
                }
                if link_relationships.status().get("ready"):
                    for relation in link_relationships.list_for_identity(identity_id):
                        if relation.get("status") != "accepted":
                            continue
                        peer_id = (
                            str(relation["recipient_id"])
                            if str(relation["requester_id"]) == identity_id
                            else str(relation["requester_id"])
                        )
                        peer = people.get(peer_id, {})
                        contacts.append(
                            {
                                "identity_id": peer_id,
                                "display_name": peer.get("display_name") or "OAP Contact",
                                "card_id": peer.get("card_id") or product_store.member_card_id(peer_id),
                            }
                        )
            except (
                public_store.PublicStoreUnavailable,
                product_store.ProductStoreUnavailable,
                link_relationships.LinkRelationshipsUnavailable,
            ):
                contacts = []
    else:
        public_card = session.get(PUBLIC_MY_CARD_SESSION_KEY)
        if isinstance(public_card, dict):
            my_card = {
                "identity_id": str(public_card.get("identity_id") or ""),
                "card_id": str(public_card.get("card_id") or ""),
                "display_name": str(public_card.get("display_name") or "OAP Member"),
                "username": "",
                "postcode": "",
                "borough": "",
                "country": "",
                "credentialed": False,
            }

    if not my_card:
        return redirect(url_for("my_card_create_page"))

    preferences = session.get("oap_my_card_preferences")
    if not isinstance(preferences, dict):
        preferences = {}
    theme = str(preferences.get("theme") or "royal")
    avatar = str(preferences.get("avatar") or "👑")
    emojis = preferences.get("emojis")
    if not isinstance(emojis, list):
        emojis = ["👑", "💜", "🌍"]

    response = make_response(
        render_template(
            "my_card.html",
            my_card=my_card,
            contacts=contacts,
            auth_user=bool(user),
            theme=theme,
            avatar=avatar,
            my_emojis=emojis,
            oap_csrf_token=web_security.csrf_token(),
        )
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/my-card/preferences")
def my_card_preferences():
    """Save bounded My Card presentation preferences in the current OAP session."""

    if not web_security.csrf_valid(request):
        return make_response("The secure session expired.", 403)
    if not isinstance(session.get(PUBLIC_MY_CARD_SESSION_KEY), dict):
        try:
            if web_security.current_authenticated_user() is None:
                return redirect(url_for("my_card_create_page"))
        except neon_auth.AuthUnavailable:
            return redirect(url_for("my_card_create_page"))

    theme = _form_text("theme", "royal", 32)
    if theme not in {"royal", "earth", "midnight"}:
        theme = "royal"
    avatar = _form_text("avatar", "👑", 8)
    if avatar not in {"👑", "🌍", "💜", "🔥", "🐆", "🐺", "🦁"}:
        avatar = "👑"
    allowed_emojis = {"👑", "💜", "🌍", "🔥", "🤝", "💯", "🎉", "🙏", "🐆", "🐺", "🦁", "✨"}
    selected = [
        emoji
        for emoji in request.form.getlist("emoji")
        if emoji in allowed_emojis
    ][:7]
    if not selected:
        selected = ["👑", "💜", "🌍"]

    session["oap_my_card_preferences"] = {
        "theme": theme,
        "avatar": avatar,
        "emojis": selected,
    }
    session.permanent = True
    return redirect(url_for("my_card_page"))


@app.get("/activate-founder")
def founder_activation_page():
    activation_state = founder_activation.state()
    if activation_state in {"complete", "disabled"}:
        return _founder_activation_closed()
    if activation_state != "available":
        return _founder_activation_response(
            status_code=503,
            error="Founder activation is temporarily unavailable.",
        )
    return _founder_activation_response()


@app.post("/activate-founder")
def activate_founder():
    activation_state = founder_activation.state()
    if activation_state in {"complete", "disabled"}:
        return _founder_activation_closed()
    if activation_state != "available":
        return _founder_activation_response(
            status_code=503,
            error="Founder activation is temporarily unavailable.",
        )
    if not web_security.csrf_valid(request):
        return _founder_activation_response(
            status_code=403,
            error="The secure session expired. Refresh and try again.",
        )
    if not web_security.AUTH_BURST_LIMITER.allow(_auth_rate_key("activation")):
        return _founder_activation_response(
            status_code=429,
            error="Too many activation attempts. Wait five minutes and try again.",
        )
    if not founder_activation.token_allowed(_form_secret("activation_code", 512)):
        return _founder_activation_response(
            status_code=403,
            error="The activation details were not recognised.",
        )

    password = _form_secret("password", 129)
    confirmation = _form_secret("password_confirmation", 129)
    if password != confirmation:
        return _founder_activation_response(
            status_code=400,
            error="The two private password entries do not match.",
        )
    if len(password) < 12 or len(password) > 128 or not password.strip():
        return _founder_activation_response(
            status_code=400,
            error="Choose a private password between 12 and 128 characters.",
        )

    try:
        result = founder_activation.activate(password)
    except founder_activation.ActivationUnavailable:
        return _founder_activation_response(
            status_code=503,
            error="Founder activation is temporarily unavailable.",
        )
    if result == "complete":
        return _founder_activation_closed()
    if result != "activated":
        return _founder_activation_response(
            status_code=400,
            error=(
                "Managed identity rejected those setup details. Use a unique "
                "password between 12 and 128 characters, then enter the same "
                "password twice."
            ),
        )

    session[FOUNDER_ACTIVATED_SESSION_KEY] = True
    session.permanent = True
    return redirect(url_for("auth_page", next="/my-world"))


@app.post("/auth/sign-in")
@app.post("/library/auth/sign-in", endpoint="library_auth_sign_in")
def auth_sign_in():
    next_path = (
        _safe_library_next(request.form.get("next"))
        if request.endpoint == "library_auth_sign_in"
        else _safe_next(request.form.get("next"))
    )
    founder_only = _founder_only_path(next_path)
    if not web_security.csrf_valid(request):
        return _auth_page_response(
            status_code=403,
            error="The secure session expired. Refresh and try again.",
            next_path=next_path,
        )
    password = _form_secret("password", 1024)
    if not password:
        return _auth_page_response(
            status_code=400,
            error=(
                "Enter your private password."
                if founder_only
                else "Enter your email and password."
            ),
            next_path=next_path,
        )
    local_founder_ready = founder_only and neon_auth.local_founder_ready()
    email = (
        neon_auth.configured_founder_email()
        if founder_only
        else _form_text("email", "", 320).lower()
    )
    if not email and not local_founder_ready:
        return _auth_page_response(
            status_code=503 if founder_only else 400,
            error=(
                "Private access is temporarily unavailable."
                if founder_only
                else "Enter your email and password."
            ),
            next_path=next_path,
        )
    auth_rate_key = _auth_rate_key()
    if not web_security.AUTH_BURST_LIMITER.allow(auth_rate_key):
        return _auth_page_response(
            status_code=429,
            error="Too many sign-in attempts. Wait five minutes and try again.",
            next_path=next_path,
        )
    try:
        result = neon_auth.sign_in(email, password)
    except neon_auth.AuthUnavailable:
        return _auth_page_response(
            status_code=503,
            error="Secure identity verification is temporarily unavailable.",
            next_path=next_path,
        )
    if neon_auth.temporarily_unavailable(result):
        return _auth_page_response(
            status_code=503,
            error="Secure identity verification is temporarily unavailable.",
            next_path=next_path,
        )
    if not neon_auth.successful(result):
        return _auth_page_response(
            status_code=401,
            error=(
                "Private password not recognised."
                if founder_only
                else "Email or password not recognised."
            ),
            next_path=next_path,
        )
    web_security.AUTH_BURST_LIMITER.reset_key(auth_rate_key)
    response = redirect(next_path)
    if not _apply_auth_cookies(response, result.set_cookie_headers):
        return _auth_page_response(
            status_code=502,
            error="A secure session could not be established. Try again.",
            next_path=next_path,
        )
    return response


@app.post("/auth/sign-out")
def auth_sign_out():
    if not web_security.csrf_valid(request):
        return _csrf_failure()
    known_names = tuple(
        session.get(neon_auth.AUTH_COOKIE_NAMES_SESSION_KEY, ())
        if isinstance(
            session.get(neon_auth.AUTH_COOKIE_NAMES_SESSION_KEY), (list, tuple)
        )
        else ()
    )
    cookie_header = web_security.auth_cookie_header()
    upstream_headers = ()
    if cookie_header:
        try:
            upstream_headers = neon_auth.sign_out(cookie_header).set_cookie_headers
        except neon_auth.AuthUnavailable:
            app.logger.warning("neon_auth_sign_out_unavailable")
    session.clear()
    response = redirect(url_for("home"))
    for header in upstream_headers:
        scoped = neon_auth.scoped_set_cookie(header)
        if scoped:
            response.headers.add("Set-Cookie", scoped)
    for name in known_names:
        response.set_cookie(
            str(name),
            "",
            max_age=0,
            expires=0,
            path="/",
            secure=app.config["SESSION_COOKIE_SECURE"],
            httponly=True,
            samesite="Lax",
        )
    return response

@app.get("/tv")
@app.get("/oap-tv")
@app.get("/media")
@app.get("/oap-media")
@app.get("/tv-media")
def oap_tv_media_front_door():
    """Keep all public TV/Media entry points aligned to one canonical OAP surface."""

    return redirect(
        url_for("spot_capability_front_door", capability_slug="tv-media"),
        code=302,
    )


@app.get("/events")
def oap_events_front_door():
    """Public OAP Events door: canonical discovery surface."""

    return redirect(
        url_for("spot_capability_front_door", capability_slug="events"),
        code=302,
    )


@app.get("/events/mine")
def oap_events_mine_front_door():
    """Personal Events door without inventing booking state."""

    return redirect(
        url_for("spot_capability_front_door", capability_slug="events", view="mine"),
        code=302,
    )


@app.get("/events/organise")
def oap_events_organise_front_door():
    """The Plug organiser door; persistent organiser actions remain separately gated."""

    return redirect(
        url_for("spot_capability_front_door", capability_slug="events", view="organise"),
        code=302,
    )


@app.get("/the-spot")
def the_spot_front_door():
    """Render the public postcode-community product without internal details."""

    response = make_response(
        render_template(
            "spot.html",
            hierarchy=products.get_public_product_hierarchy(),
        )
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/the-spot/<capability_slug>")
def spot_capability_front_door(capability_slug):
    """Render one Spot experience and its bounded live function when available."""

    capability = products.get_public_spot_capability(capability_slug)
    if capability is None:
        response = jsonify(
            error={
                "code": "not_found",
                "message": "That Spot experience is unavailable.",
            }
        )
        response.status_code = 404
    elif capability_slug == "languages":
        return _world_languages_response()
    elif capability_slug == "carnival":
        return _carnival_intelligence_response()
    elif capability_slug == "arena":
        return _arena_intelligence_response()
    else:
        user = None
        try:
            user = web_security.current_authenticated_user()
        except neon_auth.AuthUnavailable:
            user = None
        context = {
            "location": None,
            "location_error": None,
            "market_products": [],
            "market_reviews": {},
            "market_supplier_projection": {},
            "my_pod_products": [],
            "signal_posts": [],
            "room_messages": [],
            "sika": None,
            "workspace": None,
            "workspace_records": [],
            "private_unavailable": False,
            "merchant_certified": False,
            "merchant_certification_unavailable": False,
        }
        if capability_slug == "maps-weather-travel" and request.args.get("location"):
            try:
                context["location"] = location_intelligence.lookup_with_weather(
                    request.args.get("location")
                )
            except ValueError as exc:
                context["location_error"] = str(exc)
            except location_intelligence.LocationUnavailable:
                context["location_error"] = "live_location_unavailable"
        if capability_slug in {"pulse", "signal", "postcode-rooms"}:
            public = _load_public_snapshot()
            context["signal_posts"] = public["signal_posts"]
            context["room_messages"] = public["team_messages"]
        if capability_slug in {"market", "businesses"} and public_store.status()["configured"]:
            try:
                context["market_products"] = product_store.list_products()
                product_ids = [
                    item["product_id"] for item in context["market_products"]
                ]
                context["market_reviews"] = reviews.summaries(product_ids)
                context["market_supplier_projection"] = (
                    market_supplier_network.STORE.public_projection(
                        product_ids=product_ids
                    )
                )
            except (
                product_store.ProductStoreUnavailable,
                reviews.ReviewsUnavailable,
                market_supplier_network.SupplierNetworkUnavailable,
            ):
                context["private_unavailable"] = True
        workspace_map = {
            "pulse": "signals",
            "signal": "signals",
            "postcode-rooms": "signals",
            "events": "ecosystem",
            "carnival": "ecosystem",
            "discovery": "maps",
            "businesses": "market",
            "creators": "tv",
            "community-progress": "signals",
            "support": "governance",
            "maps-weather-travel": "maps",
            "market": "market",
            "movement-delivery": "transport",
            "safety": "governance",
            "my-world": "identity",
            "tv-media": "tv",
            "membership": "ecosystem",
            "sika": "sika",
        }
        workspace_id = workspace_map.get(capability_slug)
        if user and public_store.status()["configured"]:
            try:
                public_store.ensure_authenticated_user(
                    str(user["id"]),
                    email=str(user["email"]),
                    display_name=str(user["name"]),
                )
                if capability_slug == "sika":
                    context["sika"] = product_store.sika_summary(str(user["id"]))
                if capability_slug == "market":
                    try:
                        merchant_status = certification.identity_status(
                            str(user["id"])
                        )
                        context["merchant_certified"] = bool(
                            merchant_status.get("merchant")
                        )
                        if context["merchant_certified"]:
                            context["my_pod_products"] = (
                                market_supplier_network.STORE.owner_pod_products(
                                    seller_identity_id=str(user["id"])
                                )
                            )
                    except certification.CertificationUnavailable:
                        context["merchant_certification_unavailable"] = True
                    except market_supplier_network.SupplierNetworkUnavailable:
                        context["private_unavailable"] = True
                if workspace_id:
                    context["workspace"] = workspaces.get(workspace_id)
                    context["workspace_records"] = workspaces.list_records(
                        str(user["id"]), workspace_id, limit=10
                    )
            except (
                public_store.PublicStoreUnavailable,
                product_store.ProductStoreUnavailable,
                workspaces.WorkspaceUnavailable,
            ):
                context["private_unavailable"] = True
        template_name = "market.html" if capability_slug == "market" else "spot_capability.html"
        if capability_slug == "events":
            template_name = "events.html"
        response = make_response(
            render_template(
                template_name,
                capability=capability,
                auth_user=user,
                **context,
            )
        )
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/the-link")
def the_link_front_door():
    """Open The Link inside The Spot."""

    response = make_response(
        render_template(
            "the_link.html",
            views=linkup.LINK_DASHBOARD_VIEWS,
            boundaries=linkup.RELATED_COMMUNICATION_BOUNDARIES,
            validation=linkup.validate_link_scope(),
        )
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/linkup")
def linkup_front_door():
    """Open LinkUp inside The Link."""

    if str(request.args.get("intent") or "").strip().casefold() == "ptt":
        return redirect("/ptt")

    user = None
    dashboard = None
    unavailable = False
    relationships_ready = False
    relationships = []
    my_card = None
    try:
        user = web_security.current_authenticated_user()
    except neon_auth.AuthUnavailable:
        user = None

    if not user:
        public_card = session.get(PUBLIC_MY_CARD_SESSION_KEY)
        if isinstance(public_card, dict):
            my_card = {
                "identity_id": str(public_card.get("identity_id") or ""),
                "card_id": str(public_card.get("card_id") or ""),
                "display_name": str(public_card.get("display_name") or "OAP Member"),
                "username": "",
                "postcode": "",
                "borough": "",
                "country": "",
                "credentialed": False,
            }

    if user:
        identity_id = str(user["id"])
        my_card = {
            "identity_id": identity_id,
            "card_id": product_store.member_card_id(identity_id),
            "display_name": str(user["name"]),
            "username": "",
            "postcode": "",
            "borough": "",
            "country": "",
        }

    if user and public_store.status()["configured"]:
        try:
            public_store.ensure_authenticated_user(
                str(user["id"]),
                email=str(user["email"]),
                display_name=str(user["name"]),
            )
            dashboard = product_store.linkup_dashboard(str(user["id"]))
            if dashboard and dashboard.get("my_card"):
                my_card = dashboard["my_card"]
        except (
            public_store.PublicStoreUnavailable,
            product_store.ProductStoreUnavailable,
        ):
            unavailable = True

        try:
            relationship_state = link_relationships.status()
            relationships_ready = bool(relationship_state.get("ready"))
            if relationships_ready:
                relationships = link_relationships.list_for_identity(str(user["id"]))
        except link_relationships.LinkRelationshipsUnavailable:
            relationships_ready = False

    if user:
        identity_id = str(user["id"])
        relation_by_peer = {}
        for relation in relationships:
            peer_id = (
                relation["recipient_id"]
                if relation["requester_id"] == identity_id
                else relation["requester_id"]
            )
            relation["peer_id"] = peer_id
            relation["direction"] = (
                "outgoing" if relation["requester_id"] == identity_id else "incoming"
            )
            relation_by_peer[peer_id] = relation

        if dashboard:
            for person in dashboard.get("directory", []):
                relation = relation_by_peer.get(person["identity_id"])
                person["link_status"] = relation["status"] if relation else "none"
                person["link_direction"] = relation["direction"] if relation else "none"
                person["relationship_id"] = relation["relationship_id"] if relation else None

            people_by_id = {
                person["identity_id"]: person
                for person in dashboard.get("directory", [])
            }
            for relation in relationships:
                peer = people_by_id.get(relation["peer_id"], {})
                relation["peer_display_name"] = peer.get("display_name") or relation["peer_id"]
                relation["peer_card_id"] = peer.get("card_id") or product_store.member_card_id(
                    relation["peer_id"]
                )

            existing_thread_ids = {
                thread["other_identity_id"]
                for thread in dashboard.get("threads", [])
            }
            for relation in relationships:
                if relation["status"] != "accepted":
                    continue
                peer_id = relation["peer_id"]
                if peer_id in existing_thread_ids:
                    continue
                peer = people_by_id.get(peer_id, {})
                dashboard.setdefault("threads", []).append(
                    {
                        "other_identity_id": peer_id,
                        "display_name": peer.get("display_name")
                        or relation["peer_display_name"],
                        "username": peer.get("username", ""),
                        "card_id": peer.get("card_id")
                        or relation["peer_card_id"],
                        "postcode": peer.get("postcode", ""),
                        "borough": peer.get("borough", ""),
                        "country": peer.get("country", ""),
                        "unread_count": 0,
                        "latest_at": relation["created_at"],
                        "messages": [],
                    }
                )
                existing_thread_ids.add(peer_id)
            dashboard["threads"].sort(
                key=lambda item: str(item.get("latest_at") or ""),
                reverse=True,
            )

            card_identity_ids = [identity_id]
            card_identity_ids.extend(
                person.get("identity_id")
                for person in dashboard.get("directory", [])
                if person.get("identity_id")
            )
            try:
                certification_labels = certification.labels_for_identities(
                    card_identity_ids
                )
            except certification.CertificationUnavailable:
                certification_labels = {}

            if my_card:
                my_card["certifications"] = certification_labels.get(identity_id, [])
                my_card["avatar_initial"] = (
                    str(my_card.get("display_name") or "?")[:1].upper()
                )

            for person in dashboard.get("directory", []):
                peer_id = str(person.get("identity_id") or "")
                person["certifications"] = certification_labels.get(peer_id, [])
                person["avatar_initial"] = (
                    str(person.get("display_name") or "?")[:1].upper()
                )

            for thread in dashboard.get("threads", []):
                peer_id = str(thread.get("other_identity_id") or "")
                peer = people_by_id.get(peer_id, {})
                thread["certifications"] = certification_labels.get(peer_id, [])
                thread["avatar_initial"] = (
                    str(thread.get("display_name") or "?")[:1].upper()
                )
                relation = relation_by_peer.get(peer_id)
                thread["link_status"] = (
                    str(relation.get("status"))
                    if relation
                    else "accepted"
                )
                thread["link_kind"] = (
                    str(relation.get("link_kind"))
                    if relation
                    else "permanent"
                )
                thread["purpose_text"] = (
                    str(relation.get("purpose_text") or "")
                    if relation
                    else ""
                )

    link_runtime = {
        "identity": bool(user and my_card),
        "relationship": relationships_ready,
        "messaging": False,
        "safety": False,
        "privacy": False,
        "resilience": False,
    }
    try:
        store_state = product_store.status()
        link_runtime["messaging"] = bool(
            store_state.get("tables", {}).get("messages")
            and link_share.status().get("ready")
        )
    except Exception:  # noqa: BLE001,S110 - readiness remains fail closed.
        pass
    try:
        link_runtime["safety"] = bool(
            linkup_safety.status().get("ready")
            and link_youth_safety.status().get("ready")
        )
    except Exception:  # noqa: BLE001,S110
        pass
    try:
        link_runtime["privacy"] = bool(link_presence.status().get("ready"))
    except Exception:  # noqa: BLE001,S110
        pass
    try:
        link_runtime["resilience"] = all(
            (
                bool(link_voice.status().get("ready")),
                bool(link_call_audit.status().get("ready")),
                bool(link_signalling.status().get("ready")),
                bool(link_turn.status().get("ready")),
            )
        )
    except Exception:  # noqa: BLE001,S110
        pass
    link_runtime["live_gate"] = all(link_runtime.values())
    seven_star_gate = linkup.linkup_seven_star_status(link_runtime)

    raw_linkup_intent = str(request.args.get("intent") or "").strip().casefold()
    linkup_intent = raw_linkup_intent if raw_linkup_intent in {"message", "link-call"} else ""

    response = make_response(
        render_template(
            "linkup.html",
            link=linkup.get_public_link_dashboard(),
            auth_user=user,
            dashboard=dashboard,
            my_card=my_card,
            relationships=relationships,
            relationships_ready=relationships_ready,
            seven_star_gate=seven_star_gate,
            private_unavailable=unavailable,
            linkup_intent=linkup_intent,
        )
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/linkup/send")
@web_security.login_required(api=True)
def linkup_send():
    if not web_security.csrf_valid(request):
        return _csrf_failure()
    user = web_security.current_authenticated_user()
    if not web_security.PUBLIC_WRITE_LIMITER.allow(str(user["id"])):
        return _rate_failure()
    try:
        public_store.ensure_authenticated_user(
            str(user["id"]),
            email=str(user["email"]),
            display_name=str(user["name"]),
        )
        product_store.send_message(
            str(user["id"]),
            request.form.get("recipient_id"),
            _form_text("body", "", 4000),
        )
    except ValueError as exc:
        return jsonify(error={"code": str(exc)}), 400
    except (
        public_store.PublicStoreUnavailable,
        product_store.ProductStoreUnavailable,
    ):
        return jsonify(error={"code": "linkup_unavailable"}), 503
    return redirect(url_for("linkup_front_door"))


@app.post("/linkup/messages/<message_id>/read")
@web_security.login_required(api=True)
def linkup_read(message_id):
    if not web_security.csrf_valid(request):
        return _csrf_failure()
    user = web_security.current_authenticated_user()
    try:
        if not product_store.mark_message_read(str(user["id"]), message_id):
            return jsonify(error={"code": "message_not_found"}), 404
    except (ValueError, product_store.ProductStoreUnavailable):
        return jsonify(error={"code": "message_unavailable"}), 503
    return redirect(url_for("linkup_front_door"))


@app.post("/market/reviews")
@web_security.login_required(api=True)
def market_review_create():
    if not web_security.csrf_valid(request):
        return _csrf_failure()
    user = web_security.current_authenticated_user()
    if not web_security.PUBLIC_WRITE_LIMITER.allow(str(user["id"])):
        return _rate_failure()
    try:
        public_store.ensure_authenticated_user(
            str(user["id"]),
            email=str(user["email"]),
            display_name=str(user["name"]),
        )
        reviews.create_review(
            str(user["id"]),
            product_id=request.form.get("product_id"),
            rating=request.form.get("rating"),
            body=request.form.get("body"),
        )
    except ValueError as exc:
        return jsonify(error={"code": str(exc)}), 400
    except (
        public_store.PublicStoreUnavailable,
        reviews.ReviewsUnavailable,
    ):
        return jsonify(error={"code": "reviews_unavailable"}), 503
    return redirect(url_for("spot_capability_front_door", capability_slug="businesses"))


@app.post("/market/listings")
@web_security.login_required(api=True)
def market_listing_create():
    if not web_security.csrf_valid(request):
        return _csrf_failure()
    user = web_security.current_authenticated_user()
    if not web_security.PUBLIC_WRITE_LIMITER.allow(str(user["id"])):
        return _rate_failure()
    try:
        merchant_status = certification.identity_status(str(user["id"]))
        if merchant_status.get("merchant") is not True:
            return (
                jsonify(
                    error={
                        "code": "certified_merchant_required",
                        "message": (
                            "Certified Merchant status is required "
                            "before publishing a Market listing."
                        ),
                    }
                ),
                403,
            )
        public_store.ensure_authenticated_user(
            str(user["id"]),
            email=str(user["email"]),
            display_name=str(user["name"]),
        )
        made_to_order = str(request.form.get("made_to_order") or "").lower() in {
            "1",
            "true",
            "yes",
            "on",
        }
        if made_to_order:
            market_supplier_network.STORE.create_made_to_order_product(
                seller_identity_id=str(user["id"]),
                name=request.form.get("name"),
                description=request.form.get("description"),
                price=request.form.get("price"),
                garment_type=request.form.get("garment_type"),
                artwork_reference=request.form.get("artwork_reference"),
                placements=[
                    item.strip()
                    for item in str(request.form.get("placements") or "").split(",")
                    if item.strip()
                ],
                colors=[
                    item.strip()
                    for item in str(request.form.get("colors") or "").split(",")
                    if item.strip()
                ],
                sizes=[
                    item.strip()
                    for item in str(request.form.get("sizes") or "").split(",")
                    if item.strip()
                ],
                supplier_slug=request.form.get("supplier_slug"),
                supplier_label=request.form.get("supplier_label"),
                supplier_product_ref=request.form.get("supplier_product_ref"),
                supplier_variant_ref=request.form.get("supplier_variant_ref"),
                evidence_reference=request.form.get("supplier_evidence_reference"),
            )
        else:
            product_store.create_product(
                str(user["id"]),
                name=request.form.get("name"),
                description=request.form.get("description"),
                price=request.form.get("price"),
            )
    except ValueError as exc:
        return jsonify(error={"code": str(exc)}), 400
    except certification.CertificationUnavailable:
        return jsonify(error={"code": "merchant_certification_unavailable"}), 503
    except (
        public_store.PublicStoreUnavailable,
        product_store.ProductStoreUnavailable,
        market_supplier_network.SupplierNetworkUnavailable,
    ):
        return jsonify(error={"code": "market_unavailable"}), 503
    return redirect("/the-spot/market?mine=1#sell", code=302)


@app.post("/sika/contributions")
@web_security.login_required(api=True)
def sika_contribution_request():
    if not web_security.csrf_valid(request):
        return _csrf_failure()
    user = web_security.current_authenticated_user()
    if not web_security.PUBLIC_WRITE_LIMITER.allow(str(user["id"])):
        return _rate_failure()
    try:
        public_store.ensure_authenticated_user(
            str(user["id"]),
            email=str(user["email"]),
            display_name=str(user["name"]),
        )
        workspaces.add_record(
            str(user["id"]),
            "sika",
            title=request.form.get("title"),
            body=request.form.get("body"),
            status="draft",
        )
    except ValueError as exc:
        return jsonify(error={"code": str(exc)}), 400
    except (public_store.PublicStoreUnavailable, workspaces.WorkspaceUnavailable):
        return jsonify(error={"code": "sika_unavailable"}), 503
    return redirect(url_for("spot_capability_front_door", capability_slug="sika"))


@app.route("/signal", methods=["POST"])
def signal():
    if not web_security.csrf_valid(request):
        return _csrf_failure()
    identity_id = web_security.ensure_session_identity()
    if not web_security.PUBLIC_WRITE_LIMITER.allow(identity_id):
        return _rate_failure()
    item = {
        "name": _form_text("name", "OAP", 80),
        "body": _form_text("body", "", 2000),
    }
    try:
        if public_store.status()["configured"]:
            public_store.add_signal(identity_id, **item)
        else:
            _prepend_bounded(signal_posts, item)
    except ValueError:
        return _rate_failure()
    except public_store.PublicStoreUnavailable:
        return _public_write_failure()
    return redirect("/#signal")

@app.route("/room", methods=["POST"])
def room():
    if not web_security.csrf_valid(request):
        return _csrf_failure()
    identity_id = web_security.ensure_session_identity()
    if not web_security.PUBLIC_WRITE_LIMITER.allow(identity_id):
        return _rate_failure()
    item = {
        "room": _form_text("room", "Team Room", 80),
        "name": _form_text("name", "Visitor", 80),
        "message": _form_text("message", "", 2000),
    }
    if item["room"] not in {f"{team[2]} Team Room" for team in teams}:
        return jsonify(error={"code": "invalid_room"}), 400
    try:
        if public_store.status()["configured"]:
            public_store.add_room_message(identity_id, **item)
        else:
            _prepend_bounded(team_messages, item)
    except ValueError:
        return _rate_failure()
    except public_store.PublicStoreUnavailable:
        return _public_write_failure()
    return redirect("/world-cup#teams")


@app.post("/postcode-rooms")
def postcode_room():
    """Post to a bounded public postcode room without crossing My World."""

    if not web_security.csrf_valid(request):
        return _csrf_failure()
    identity_id = web_security.ensure_session_identity()
    if not web_security.PUBLIC_WRITE_LIMITER.allow(identity_id):
        return _rate_failure()
    postcode = " ".join(_form_text("postcode", "", 16).upper().split())
    if len(postcode) < 2 or not postcode.replace(" ", "").isalnum():
        return jsonify(error={"code": "invalid_postcode_room"}), 400
    item = {
        "room": f"{postcode} Postcode Room",
        "name": _form_text("name", "Visitor", 80),
        "message": _form_text("message", "", 2000),
    }
    if not item["message"]:
        return jsonify(error={"code": "message_required"}), 400
    try:
        if public_store.status()["configured"]:
            public_store.add_room_message(identity_id, **item)
        else:
            _prepend_bounded(team_messages, item)
    except ValueError:
        return _rate_failure()
    except public_store.PublicStoreUnavailable:
        return _public_write_failure()
    query = urlparse.urlencode({"postcode": postcode})
    return redirect(f"/the-spot/postcode-rooms?{query}")

@app.route("/flag", methods=["POST"])
def flag():
    if not web_security.csrf_valid(request):
        return _csrf_failure()
    identity_id = web_security.ensure_session_identity()
    if not web_security.PUBLIC_WRITE_LIMITER.allow(identity_id):
        return _rate_failure()
    team = _form_text("team", "", 120)
    if team not in {item[2] for item in teams}:
        return jsonify(error={"code": "invalid_team"}), 400
    try:
        if public_store.status()["configured"]:
            public_store.add_flag(identity_id, team=team)
        else:
            flag_counts[team] = flag_counts.get(team, 0) + 1
    except ValueError:
        return _rate_failure()
    except public_store.PublicStoreUnavailable:
        return _public_write_failure()
    return redirect("/world-cup#teams")

@app.get("/my-world")
@web_security.login_required(founder_only=True)
def my_world():
    user = web_security.current_authenticated_user()
    if user is None:  # pragma: no cover - decorator is the fail-closed gate
        return redirect(url_for("auth_page"))
    identity_id = str(user["id"])
    profile = {
        "nickname": str(user["name"]),
        "postcode": "",
        "borough": "",
        "county": "",
        "country": "",
        "continent": "",
    }
    try:
        if public_store.status()["configured"]:
            public_store.ensure_authenticated_user(
                identity_id,
                email=str(user["email"]),
                display_name=str(user["name"]),
                store_email=False,
            )
            profile = public_store.get_profile(identity_id) or profile
        else:
            profile = profiles.get(identity_id, profile)
    except public_store.PublicStoreUnavailable:
        response = make_response(
            render_template(
                "my_world.html",
                auth_user=user,
                profile=profile,
                workspaces=workspaces.WORKSPACES,
                private_store_unavailable=True,
            ),
            503,
        )
        response.headers["Cache-Control"] = "no-store"
        return response
    response = make_response(
        render_template(
            "my_world.html",
            auth_user=user,
            profile=profile,
            workspaces=workspaces.WORKSPACES,
            private_store_unavailable=False,
        )
    )
    response.headers["Cache-Control"] = "private, no-store"
    return response


@app.get("/myworld")
@web_security.login_required(founder_only=True)
def myworld_legacy_get():
    return redirect(url_for("my_world"))


@app.post("/myworld")
@web_security.login_required(founder_only=True)
def myworld():
    if not web_security.csrf_valid(request):
        return _csrf_failure()
    user = web_security.current_authenticated_user()
    if user is None:  # pragma: no cover - decorator is the fail-closed gate
        return redirect(url_for("auth_page"))
    identity_id = str(user["id"])
    if not web_security.PUBLIC_WRITE_LIMITER.allow(identity_id):
        return _rate_failure()
    item = {
        "nickname": _form_text("nickname", "OAP Visitor", 80),
        "postcode": _form_text("postcode", "", 16).upper(),
        "borough": _form_text("borough", "", 120),
        "county": _form_text("county", "", 120),
        "country": _form_text("country", "", 80),
        "continent": _form_text("continent", "", 80),
    }
    try:
        if public_store.status()["configured"]:
            public_store.ensure_authenticated_user(
                identity_id,
                email=str(user["email"]),
                display_name=str(user["name"]),
                store_email=False,
            )
            public_store.update_profile(identity_id, **item)
        else:
            profiles[identity_id] = item
    except public_store.PublicStoreUnavailable:
        return _public_write_failure()
    return redirect(url_for("my_world"))


@app.get("/my-world/<workspace_id>")
@web_security.login_required(founder_only=True)
def my_world_workspace(workspace_id):
    workspace = workspaces.get(workspace_id)
    if workspace is None:
        return jsonify(error={"code": "workspace_not_found"}), 404
    user = web_security.current_authenticated_user()
    try:
        public_store.ensure_authenticated_user(
            str(user["id"]),
            email=str(user["email"]),
            display_name=str(user["name"]),
            store_email=False,
        )
        records = workspaces.list_records(str(user["id"]), workspace_id)
    except (public_store.PublicStoreUnavailable, workspaces.WorkspaceUnavailable):
        return jsonify(error={"code": "workspace_unavailable"}), 503
    response = make_response(
        render_template(
            "workspace.html",
            workspace=workspace,
            records=records,
        )
    )
    response.headers["Cache-Control"] = "private, no-store"
    return response


@app.post("/my-world/<workspace_id>/records")
@web_security.login_required(api=True, founder_only=True)
def my_world_workspace_record(workspace_id):
    if not web_security.csrf_valid(request):
        return _csrf_failure()
    workspace = workspaces.get(workspace_id)
    if workspace is None:
        return jsonify(error={"code": "workspace_not_found"}), 404
    user = web_security.current_authenticated_user()
    if not web_security.PUBLIC_WRITE_LIMITER.allow(str(user["id"])):
        return _rate_failure()
    try:
        public_store.ensure_authenticated_user(
            str(user["id"]),
            email=str(user["email"]),
            display_name=str(user["name"]),
            store_email=False,
        )
        workspaces.add_record(
            str(user["id"]),
            workspace_id,
            title=_form_text("title", "", 160),
            body=_form_text("body", "", 5000),
            status=_form_text("status", "active", 16),
        )
    except ValueError as exc:
        return jsonify(error={"code": str(exc)}), 400
    except (public_store.PublicStoreUnavailable, workspaces.WorkspaceUnavailable):
        return jsonify(error={"code": "workspace_unavailable"}), 503
    return redirect(url_for("my_world_workspace", workspace_id=workspace_id))


def _readiness_snapshot():
    architecture = validate_architecture()
    registry = validate_agent_registry()
    database = db_status()
    community = public_store.status()
    smi = smi_chat_runtime.health()
    auth = neon_auth.status()
    checks = {
        "architecture_integrity": architecture["passed"],
        "registry_integrity": registry["passed"],
        "registry_activation_ready": registry["ready_for_activation"],
        "database_initialized": bool(database.get("initialized")),
        "durable_public_store": bool(community["durable"]),
        "session_secret_configured": SESSION_SECRET_CONFIGURED,
        "neon_auth_configured": auth["valid"],
        "private_auth_required": os.environ.get(
            "OAP_AUTH_REQUIRED", "false"
        ).lower()
        == "true",
        "csrf_protection": True,
        "bounded_rate_controls": True,
        "smi_3x7_ready": smi["status"] == "green" and smi["green"] == smi["total"],
        "structured_request_logs": bool(REQUEST_LOGGER.handlers)
        and REQUEST_LOGGER.isEnabledFor(logging.INFO),
    }
    return {
        "checks": checks,
        "green": sum(checks.values()),
        "total": len(checks),
        "database": database,
        "community": community,
        "smi": smi,
        "auth": auth,
    }


def _platform_health_snapshot():
    """Return deploy health without conflating it with human/business gates."""

    database = db_status()
    auth = neon_auth.status()
    checks = {
        "database_reachable": bool(database.get("reachable")),
        "required_schema": bool(database.get("initialized")),
        "session_secret": SESSION_SECRET_CONFIGURED,
        "auth_configuration": bool(auth.get("valid")),
        "private_auth_gate": os.environ.get(
            "OAP_AUTH_REQUIRED", "false"
        ).lower()
        == "true",
    }
    return {"ready": all(checks.values()), "checks": checks}


@app.get("/livez")
def livez():
    response = jsonify(status="alive")
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/healthz")
def healthz():
    """Return only the coarse health state needed by the platform."""

    platform = _platform_health_snapshot()
    response = jsonify(status="healthy" if platform["ready"] else "unavailable")
    response.headers["Cache-Control"] = "no-store"
    return response


INFRASTRUCTURE_SECTION_DEFINITIONS = (
    {"slug":"command","icon":"🏗️","name":"Infrastructure Command","features":["Overall status","Live services","System alerts","Infrastructure activity"]},
    {"slug":"database","icon":"🗄️","name":"Database","features":["Neon Postgres","Schema and migrations","HRM memory","Durable community data"]},
    {"slug":"deployment","icon":"🚀","name":"Hosting & Deployment","features":["Render service","GitHub revision","Build identity","Production mode"]},
    {"slug":"network","icon":"🌐","name":"Network","features":["Service port","API Gateway","NEXUS routing","Location providers"]},
    {"slug":"storage","icon":"💾","name":"Storage","features":["Owner-scoped workspaces","Conversation memory","Market records","SIKA ledger"]},
    {"slug":"security","icon":"🛡️","name":"Security","features":["Neon identity","Permissions","Human Authority","Guardian audit"]},
    {"slug":"performance","icon":"📈","name":"Performance","features":["Structured request timing","Bounded I/O","Rate controls","Telemetry delivery"]},
    {"slug":"services","icon":"🟢","name":"Service Health","features":["OAP World","My World","LinkUp","Market and SIKA"]},
    {"slug":"local","icon":"📱","name":"Local Infrastructure","features":["Termux","Flask services","Ollama","Offline local-first mode"]},
    {"slug":"cloud","icon":"☁️","name":"Cloud Infrastructure","features":["Neon Postgres","Render","GitHub revision","Datadog"]},
    {"slug":"monitoring","icon":"📊","name":"Logs & Monitoring","features":["Request logs","Errors","Route health","Datadog metrics"]},
    {"slug":"recovery","icon":"♻️","name":"Recovery & Maintenance","features":["Restore checkpoint","Database branches","Rollback","Incident history"]},
)


def _section_state(checks):
    values = tuple(bool(value) for value in checks.values())
    if values and all(values):
        return "LIVE"
    if any(values):
        return "DEGRADED"
    return "WAITING"


def _infrastructure_sections():
    readiness = _readiness_snapshot()
    authority_probe = authority.status()
    approval_probe = approval_service.status()
    judgement_probe = judgement.status()
    product_probe = product_store.status()
    workspace_probe = workspaces.status()
    location_probe = location_intelligence.status()
    datadog_probe = telemetry.status()
    render_live = os.environ.get("RENDER", "").lower() == "true"
    revision_present = bool(
        os.environ.get("RENDER_GIT_COMMIT")
        or os.environ.get("OAP_ENV_REVISION")
    )
    production_mode = os.environ.get("OAP_LOCAL_MODE", "false").lower() != "true"
    product_tables_ready = bool(product_probe.get("ready"))
    probe_sets = {
        "command": {
            "database": readiness["checks"]["database_initialized"],
            "identity": authority_probe["active_level_zero"],
            "judgement": judgement_probe["schema_ready"],
            "services": product_tables_ready,
        },
        "database": {
            "reachable": readiness["database"].get("reachable", False),
            "migration": readiness["checks"]["database_initialized"],
            "community": readiness["checks"]["durable_public_store"],
            "judgement_schema": judgement_probe["schema_ready"],
        },
        "deployment": {
            "render": render_live,
            "revision": revision_present,
            "production": production_mode,
        },
        "network": {
            "nexus": readiness["smi"]["checks"].get("nexus", False),
            "chat_route": readiness["smi"]["checks"].get("chat_route", False),
            "location_providers": location_probe["ready"],
        },
        "storage": {
            "workspaces": workspace_probe["ready"],
            "conversation_memory": readiness["smi"]["checks"].get("conversation_memory", False),
            "product_tables": product_tables_ready,
        },
        "security": {
            "auth": readiness["checks"]["neon_auth_configured"],
            "private_gate": readiness["checks"]["private_auth_required"],
            "human_authority": authority_probe["ready"],
            "approval_receipt": approval_probe["ready"],
            "audit": readiness["smi"]["checks"].get("audit", False),
        },
        "performance": {
            "request_logs": readiness["checks"]["structured_request_logs"],
            "rate_controls": readiness["checks"]["bounded_rate_controls"],
            "bounded_provider_io": True,
            "telemetry_delivery": datadog_probe["delivery_verified"],
        },
        "services": {
            "world": True,
            "my_world": workspace_probe["ready"],
            "linkup_market_sika": product_tables_ready,
            "smi": readiness["checks"]["smi_3x7_ready"],
        },
        "local": {
            "flask": True,
            "local_first_supported": True,
            "mode_declared": os.environ.get("OAP_LOCAL_MODE", "").lower()
            in {"true", "false"},
        },
        "cloud": {
            "neon": readiness["database"].get("reachable", False),
            "render": render_live,
            "revision": revision_present,
            "datadog": datadog_probe["ready"],
        },
        "monitoring": {
            "structured_logs": readiness["checks"]["structured_request_logs"],
            "request_ids": True,
            "datadog": datadog_probe["ready"],
        },
        "recovery": {
            "checkpoint": bool(os.environ.get("OAP_RECOVERY_CHECKPOINT", "").strip()),
            "rollback_revision": revision_present,
        },
    }
    sections = []
    for definition in INFRASTRUCTURE_SECTION_DEFINITIONS:
        checks = probe_sets[definition["slug"]]
        state = _section_state(checks)
        if state == "LIVE" and definition["slug"] in {"local", "recovery"}:
            state = "READY"
        sections.append(
            {
                **definition,
                "status": state,
                "checks": checks,
                "passed": sum(bool(value) for value in checks.values()),
                "total": len(checks),
            }
        )
    return sections


@app.get("/infrastructure")
@web_security.login_required(founder_only=True)
def infrastructure_dashboard():
    sections = _infrastructure_sections()
    return render_template("infrastructure.html", sections=[
        dict(section, href=url_for("infrastructure_section", section=section["slug"]))
        for section in sections
    ], green=sum(item["status"] in {"LIVE", "READY"} for item in sections), total=len(sections))


@app.get("/infrastructure/<section>")
@web_security.login_required(api=True, founder_only=True)
def infrastructure_section(section):
    selected = next((item for item in _infrastructure_sections() if item["slug"] == section), None)
    if selected is None:
        return jsonify(status="not_found", section=section), 404
    checks = {
        **selected["checks"],
        "route": True,
        "human_authority_final": True,
    }
    if section == "database":
        database = db_status()
        community = public_store.status()
        checks.update({
            "neon_postgres": database.get("backend") == "postgresql",
            "database": "neondb",
            "required_schema_verified": bool(database.get("initialized")),
            "community_data_durable": bool(community["durable"]),
        })
    elif section == "deployment":
        checks.update({
            "render": os.environ.get("RENDER", "").lower() == "true",
            "revision_present": bool(
                os.environ.get("RENDER_GIT_COMMIT")
                or os.environ.get("OAP_ENV_REVISION")
            ),
            "production": os.environ.get("OAP_LOCAL_MODE", "false").lower()
            != "true",
        })
    elif section == "services":
        architecture = validate_architecture()
        registry = validate_agent_registry()
        checks.update({
            "architecture": architecture["passed"],
            "agent_registry": registry["passed"],
            "activation_ready": registry["ready_for_activation"],
        })
    return jsonify(system="OAP Infrastructure", section=selected, checks=checks)


@app.get("/api/infrastructure/status")
@web_security.login_required(api=True, founder_only=True)
def infrastructure_status():
    readiness = _readiness_snapshot()
    sections = _infrastructure_sections()
    ready = all(item["status"] in {"LIVE", "READY"} for item in sections)
    return jsonify(
        status="live" if ready else "degraded",
        count=len(sections),
        live=sum(item["status"] == "LIVE" for item in sections),
        ready=sum(item["status"] == "READY" for item in sections),
        degraded=sum(item["status"] == "DEGRADED" for item in sections),
        waiting=sum(item["status"] == "WAITING" for item in sections),
        checks=readiness["checks"],
        database={
            "provider": "Neon Postgres",
            "database": "neondb",
            "initialized": bool(readiness["database"].get("initialized")),
            "community_data_durable": bool(readiness["community"]["durable"]),
        },
        deployment={
            "provider": "Render",
            "service": "on-any-postcode",
            "revision_present": bool(
                os.environ.get("RENDER_GIT_COMMIT")
                or os.environ.get("OAP_ENV_REVISION")
            ),
        },
        sections=sections,
        governance={"human_authority_final":True},
    )


@app.get("/api/oap-lab/status")
@web_security.login_required(api=True, founder_only=True)
def oap_lab_status():
    """Founder-only read-only LAB evidence surface; never changes release state."""
    from mission_control import postgres_db, smi_receipt_backend

    immutability = workspaces.lab_immutability_status()
    recovery = smi_receipt_backend.backend_configuration_status()
    independent_recovery_configured = bool(
        recovery.get("durable_backend_configured")
        and recovery.get("hrm_host_sha256")
        and recovery.get("main_host_sha256")
        and recovery["hrm_host_sha256"] != recovery["main_host_sha256"]
    )
    live_recovery_identity_proven = bool(
        recovery.get("live_store_identity_proven")
    )
    database_immutability_proven = bool(
        immutability.get("database_enforced")
    )
    release_proof_complete = bool(
        database_immutability_proven
        and independent_recovery_configured
        and live_recovery_identity_proven
    )
    response = jsonify(
        system="OAP LAB",
        mode="founder_private_evidence",
        revision=(
            os.environ.get("RENDER_GIT_COMMIT")
            or os.environ.get("OAP_ENV_REVISION")
            or "unreported"
        ),
        database_authority={
            "provider": "render" if postgres_db.lab_database_source() in {"platform_database_url", "lab_primary", "lab_primary_b64"} else "unconfigured",
            "source": postgres_db.lab_database_source(),
            "silent_fallback": False,
        },
        database={
            "immutability_proven": database_immutability_proven,
            "protective_trigger_present": bool(
                immutability.get("protective_trigger_present")
            ),
            "update_denied_by_role": bool(immutability.get("update_denied")),
            "delete_denied_by_role": bool(immutability.get("delete_denied")),
            "probe_error": immutability.get("error"),
        },
        recovery={
            "independent_backend_configured": independent_recovery_configured,
            "live_store_identity_proven": live_recovery_identity_proven,
            "fallback_durable": bool(recovery.get("fallback_is_durable")),
            "separate_host_fingerprints_present": bool(
                recovery.get("hrm_host_sha256")
                and recovery.get("main_host_sha256")
            ),
        },
        gates={
            "stop_fail_closed": True,
            "owner_scoped": True,
            "automatic_publication": False,
            "automatic_execution": False,
            "release_proof_complete": release_proof_complete,
            "founder_final_required": True,
        },
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/oap-lab", methods=["GET", "POST"])
@web_security.login_required(founder_only=True)
def oap_lab_workbench():
    """Founder-only governed LAB workbench with explicit owner-scoped persistence."""
    from mission_control.oap_lab_research import (
        DOMAINS,
        MISSIONS,
        Experiment,
        Notebook,
        run_isolated,
    )

    values = {
        "mission": MISSIONS[0], "domain": DOMAINS[0],
        "question": "", "hypothesis": "", "falsification": "",
        "operation": "", "dataset": "", "synthetic": False,
        "human_approved": False, "stopped": False,
        "notebook_id": "", "expected_last_hash": "",
    }
    error = None
    result = None
    from mission_control import oap_lab_workspace

    if request.method == "GET" and request.args.get("notebook_id"):
        try:
            owner = web_security.current_authenticated_user()
            restored = oap_lab_workspace.reopen(
                str(owner["id"]), request.args["notebook_id"],
            )
            values.update(restored["notebook"])
            values["notebook_id"] = restored["notebook_id"]
            values["expected_last_hash"] = restored["digest"]
        except (ValueError, oap_lab_workspace.NotebookHistoryUnavailable,
                workspaces.WorkspaceUnavailable):
            return jsonify(error={"code": "notebook_unavailable"}), 404
    if request.method == "POST":
        if not web_security.csrf_valid(request):
            return _csrf_failure()
        values.update({
            key: str(request.form.get(key, ""))[:limit].strip()
            for key, limit in (
                ("mission", 80), ("domain", 80), ("question", 1024),
                ("hypothesis", 1024), ("falsification", 1024),
                ("operation", 24), ("dataset", 4000),
            )
        })
        for key in ("synthetic", "human_approved", "stopped"):
            values[key] = request.form.get(key) == "yes"
        values["notebook_id"] = str(request.form.get("notebook_id", ""))[:80]
        values["expected_last_hash"] = str(request.form.get("expected_last_hash", ""))[:64]
        try:
            if values["stopped"]:
                raise PermissionError("STOP: notebook review not run")
            notebook = Notebook(
                identifier=values["notebook_id"] or str(uuid.uuid4()),
                mission=values["mission"],
                domain=values["domain"],
                question=values["question"],
                hypothesis=values["hypothesis"],
                falsification=values["falsification"],
            )
            result = {
                "mission": notebook.mission,
                "domain": notebook.domain,
                "experiment": None,
                "persisted": False,
                "scientific_truth_established": False,
                "release_ready": False,
            }
            if values["operation"]:
                if values["operation"] not in ("mean", "sum", "minimum", "maximum"):
                    raise ValueError("operation_not_allowlisted")
                try:
                    dataset = tuple(float(item.strip()) for item in values["dataset"].split(","))
                except ValueError as exc:
                    raise ValueError("synthetic_numeric_dataset_required") from exc
                experiment = Experiment(
                    identifier=str(uuid.uuid4()),
                    notebook_id=notebook.identifier,
                    operation=values["operation"],
                    dataset=dataset,
                    synthetic=values["synthetic"],
                    human_approved=values["human_approved"],
                )
                result["experiment"] = run_isolated(
                    experiment, notebook, stopped=values["stopped"],
                )
            if request.form.get("notebook_action") == "save":
                owner = web_security.current_authenticated_user()
                # Reuse the canonical workspace user registration, not a LAB identity.
                public_store.ensure_authenticated_user(
                    str(owner["id"]), email=str(owner["email"]),
                    display_name=str(owner["name"]), store_email=False,
                )
                saved = oap_lab_workspace.save(
                    str(owner["id"]), notebook,
                    expected_last_hash=values["expected_last_hash"],
                    stopped=values["stopped"],
                )
                values["notebook_id"] = saved["notebook_id"]
                values["expected_last_hash"] = saved["digest"]
                result["saved"] = saved
                result["persisted"] = True
            if request.form.get("notebook_action") == "download":
                from hashlib import sha256

                # A Founder-initiated, transient export; never an authenticated
                # store receipt, independent recovery anchor or claim promotion.
                payload = {
                    "format": "oap_lab_review_only_notebook_v1",
                    "notebook": {
                        "identifier": notebook.identifier,
                        "mission": notebook.mission,
                        "domain": notebook.domain,
                        "question": notebook.question,
                        "hypothesis": notebook.hypothesis,
                        "falsification": notebook.falsification,
                        "state": notebook.state,
                    },
                    "experiment": result["experiment"],
                    "persisted_by_oap": False,
                    "independently_recoverable": False,
                    "scientific_truth_established": False,
                    "publication_authorised": False,
                    "execution_authorised": False,
                }
                raw = json.dumps(
                    payload, sort_keys=True, separators=(",", ":"), allow_nan=False,
                ).encode("utf-8")
                response = make_response(raw)
                response.headers["Content-Type"] = "application/json"
                response.headers["Content-Disposition"] = (
                    'attachment; filename="oap-lab-notebook.json"'
                )
                response.headers["Cache-Control"] = "no-store"
                response.headers["X-OAP-Notebook-SHA256"] = sha256(raw).hexdigest()
                return response
        except (ValueError, TypeError, PermissionError) as exc:
            result = None
            error = str(exc)
        except (oap_lab_workspace.NotebookHistoryUnavailable,
                workspaces.WorkspaceUnavailable,
                public_store.PublicStoreUnavailable):
            result = None
            error = "notebook_store_unavailable"
    response = make_response(render_template(
        "oap_lab.html", missions=MISSIONS, domains=DOMAINS,
        operations=("mean", "sum", "minimum", "maximum"),
        values=values, error=error, result=result,
    ))
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/api/smi-organiser/schedules/<external_id>", methods=["GET", "PUT"])
@web_security.login_required(api=True, founder_only=True)
def smi_organiser_schedule(external_id: str):
    """Founder-only, owner-scoped schedule mirror; never executes a schedule."""
    from mission_control import organiser_schedules

    user = web_security.current_authenticated_user()
    owner_id = str(user["id"])
    try:
        if request.method == "GET":
            result = organiser_schedules.get(owner_id, external_id)
        else:
            if not web_security.csrf_valid(request):
                return _csrf_failure()
            body = request.get_json(silent=True)
            if not isinstance(body, dict):
                return jsonify(error={"code": "invalid_request"}), 400
            if str(body.get("external_id", external_id)) != external_id:
                return jsonify(error={"code": "schedule_id_mismatch"}), 400
            public_store.ensure_authenticated_user(
                owner_id, email=str(user["email"]),
                display_name=str(user["name"]),
                email_verified=bool(user.get("email_verified")),
                store_email=False,
            )
            schedule = organiser_schedules.OrganiserSchedule(
                external_id=external_id,
                title=body.get("title"),
                schedule=body.get("schedule"),
                timing_mode=body.get("timing_mode"),
                timezone=body.get("timezone", "Europe/London"),
                enabled=body.get("enabled", True),
                source=body.get("source", "chatgpt_automation"),
            )
            result = organiser_schedules.upsert(
                owner_id,
                schedule,
                expected_last_hash=str(body.get("expected_last_hash", "")),
                stopped=body.get("stopped", False),
            )
    except ValueError as exc:
        return jsonify(error={"code": str(exc)}), 400
    except PermissionError as exc:
        return jsonify(error={"code": str(exc)}), 423
    except organiser_schedules.ScheduleMirrorUnavailable as exc:
        status = 404 if str(exc) == "schedule_not_found" else 409
        return jsonify(error={"code": str(exc)}), status
    except (workspaces.WorkspaceUnavailable, public_store.PublicStoreUnavailable):
        return jsonify(error={"code": "organiser_schedule_store_unavailable"}), 503
    response = jsonify(result)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route(
    "/api/smi-organiser/connectivity-briefs/<brief_id>",
    methods=["GET", "PUT"],
)
@web_security.login_required(api=True, founder_only=True)
def smi_organiser_connectivity_brief(brief_id: str):
    """Founder-only audited intake contract; never approves or executes a brief."""
    from mission_control import connectivity_briefs

    user = web_security.current_authenticated_user()
    owner_id = str(user["id"])
    try:
        if request.method == "GET":
            result = connectivity_briefs.get(owner_id, brief_id)
        else:
            if not web_security.csrf_valid(request):
                return _csrf_failure()
            body = request.get_json(silent=True)
            if not isinstance(body, dict):
                return jsonify(error={"code": "invalid_request"}), 400
            if str(body.get("brief_id", brief_id)) != brief_id:
                return jsonify(error={"code": "connectivity_brief_id_mismatch"}), 400
            evidence_links = body.get("evidence_links", [])
            if not isinstance(evidence_links, list):
                return jsonify(error={"code": "invalid_connectivity_brief_evidence_links"}), 400
            public_store.ensure_authenticated_user(
                owner_id,
                email=str(user["email"]),
                display_name=str(user["name"]),
                email_verified=bool(user.get("email_verified")),
                store_email=False,
            )
            brief = connectivity_briefs.ConnectivityBrief(
                brief_id=brief_id,
                source_run_id=body.get("source_run_id"),
                title=body.get("title"),
                completed_at=body.get("completed_at"),
                summary=body.get("summary"),
                evidence_links=tuple(evidence_links),
                evidence_score=body.get("evidence_score"),
                decision=body.get("decision", "pending_review"),
                no_material_update=body.get("no_material_update", False),
                source=body.get("source", "chatgpt_automation"),
            )
            result = connectivity_briefs.upsert(
                owner_id,
                brief,
                expected_last_hash=str(body.get("expected_last_hash", "")),
                stopped=body.get("stopped", False),
            )
    except ValueError as exc:
        return jsonify(error={"code": str(exc)}), 400
    except PermissionError as exc:
        return jsonify(error={"code": str(exc)}), 423
    except connectivity_briefs.ConnectivityBriefUnavailable as exc:
        status = 404 if str(exc) == "connectivity_brief_not_found" else 409
        return jsonify(error={"code": str(exc)}), status
    except (workspaces.WorkspaceUnavailable, public_store.PublicStoreUnavailable):
        return jsonify(error={"code": "connectivity_brief_store_unavailable"}), 503
    response = jsonify(result)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.route("/global-affairs", methods=["GET"])
@web_security.login_required(founder_only=True)
def global_affairs_console():
    """Founder-only software console for bounded Global Affairs truth records."""
    response = make_response(render_template("global_affairs.html"))
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/api/global-affairs/<record_type>/<record_id>", methods=["GET", "PUT"])
@web_security.login_required(api=True, founder_only=True)
def global_affairs_record(record_type: str, record_id: str):
    from mission_control import global_affairs

    user = web_security.current_authenticated_user()
    owner_id = str(user["id"])
    try:
        if request.method == "GET":
            result = global_affairs.get(
                owner_id, record_type=record_type, record_id=record_id,
            )
        else:
            if not web_security.csrf_valid(request):
                return _csrf_failure()
            body = request.get_json(silent=True)
            if not isinstance(body, dict):
                return jsonify(error={"code": "invalid_request"}), 400
            expected = str(body.get("expected_last_hash", ""))
            stopped = body.get("stopped", False)
            payload = body.get("data")
            if not isinstance(payload, dict):
                return jsonify(error={"code": "typed_data_required"}), 400
            if record_type == "evidence":
                value = global_affairs.EvidenceRecord(**payload)
                result = global_affairs.save_evidence(
                    owner_id, record_id, value,
                    expected_last_hash=expected, stopped=stopped,
                )
            elif record_type == "authority":
                value = global_affairs.AuthorityGrant(**payload)
                result = global_affairs.save_authority(
                    owner_id, record_id, value,
                    expected_last_hash=expected, stopped=stopped,
                )
            elif record_type == "mission":
                value = global_affairs.MissionRecord(**payload)
                result = global_affairs.save_mission(
                    owner_id, record_id, value,
                    expected_last_hash=expected, stopped=stopped,
                )
            elif record_type == "credential":
                value = global_affairs.CredentialRecord(**payload)
                result = global_affairs.save_credential(
                    owner_id, record_id, value,
                    expected_last_hash=expected, stopped=stopped,
                )
            else:
                return jsonify(error={"code": "invalid_global_affairs_record_type"}), 400
    except (ValueError, TypeError) as exc:
        return jsonify(error={"code": str(exc)}), 400
    except PermissionError as exc:
        return jsonify(error={"code": str(exc)}), 423
    except global_affairs.GlobalAffairsUnavailable as exc:
        status = 404 if str(exc) == "global_affairs_record_not_found" else 409
        return jsonify(error={"code": str(exc)}), status
    except workspaces.WorkspaceUnavailable:
        return jsonify(error={"code": "global_affairs_store_unavailable"}), 503
    response = jsonify(result)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/api/global-affairs/credential/<record_id>/verify", methods=["GET"])
@web_security.login_required(api=True, founder_only=True)
def global_affairs_credential_verify(record_id: str):
    from mission_control import global_affairs

    user = web_security.current_authenticated_user()
    try:
        result = global_affairs.verify_credential(str(user["id"]), record_id)
    except (ValueError, TypeError) as exc:
        return jsonify(error={"code": str(exc)}), 400
    except global_affairs.GlobalAffairsUnavailable as exc:
        return jsonify(error={"code": str(exc)}), 409
    except workspaces.WorkspaceUnavailable:
        return jsonify(error={"code": "global_affairs_store_unavailable"}), 503
    response = jsonify(result)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/api/global-affairs/recovery/<authority_record_id>", methods=["POST"])
@web_security.login_required(api=True, founder_only=True)
def global_affairs_recovery(authority_record_id: str):
    from mission_control import global_affairs

    if not web_security.csrf_valid(request):
        return _csrf_failure()
    user = web_security.current_authenticated_user()
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify(error={"code": "invalid_request"}), 400
    try:
        result = global_affairs.recovery_readback(
            str(user["id"]),
            authority_record_id=authority_record_id,
            credential_record_id=body.get("credential_record_id"),
        )
    except (ValueError, TypeError) as exc:
        return jsonify(error={"code": str(exc)}), 400
    except global_affairs.GlobalAffairsUnavailable as exc:
        return jsonify(error={"code": str(exc)}), 409
    except workspaces.WorkspaceUnavailable:
        return jsonify(error={"code": "global_affairs_store_unavailable"}), 503
    response = jsonify(result)
    response.headers["Cache-Control"] = "no-store"
    return response


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
