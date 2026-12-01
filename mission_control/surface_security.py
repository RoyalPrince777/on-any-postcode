"""Network-facing boundary between public OAP and private Founder surfaces."""
from __future__ import annotations

import hmac
import ipaddress
import os
from threading import Lock
from urllib import parse as urlparse

from flask import (
    Flask,
    Request,
    current_app,
    has_app_context,
    make_response,
    redirect,
    request,
)

_GATEWAY_HEADER = "X-OAP-SMI-Gateway"
_CLIENT_IP_HEADER = "X-OAP-Client-IP"
_PRIVATE_GATEWAY_DEFAULT = "https://oap-smi.onrender.com"
_PRIVATE_PATH_PREFIXES = (
    "/mission",
    "/smi",
    "/war-room",
    "/alignment",
    "/auth",
    "/enter-my-world",
    "/my-world",
    "/myworld",
    "/the-spot/my-world",
    "/infrastructure",
    "/api/infrastructure",
    "/api/smi",
)
_PUBLIC_PRIVATE_HANDOFFS = {
    "/smi": "/mission/ollama",
    "/mission": "/mission/ollama",
    "/mission/smi": "/mission/ollama",
    "/mission/ollama": "/mission/ollama",
    "/war-room": "/mission/war-room",
    "/mission/war-room": "/mission/war-room",
    "/mission/isac": "/mission/isac-spatial/",
    "/mission/isac-spatial": "/mission/isac-spatial/",
    "/my-world": "/my-world",
    "/myworld": "/my-world",
    "/auth": "/auth",
    "/enter-my-world": "/enter-my-world",
}
_GATEWAY_COMPAT_REDIRECTS = {
    "/mission/smi": "/mission/ollama",
    "/mission/isac": "/mission/isac-spatial/",
}
_LINK_DEVICE_PATHS = frozenset({"/linkup"})
_LINK_PERMISSIONS_POLICY = (
    "camera=(self), microphone=(self), geolocation=(self), payment=()"
)
_SHARE_UPLOAD_PATH = "/linkup/share"
_SHARE_REQUEST_MAX_BYTES = 26 * 1024 * 1024

# Initial public review scope: exact read-only paths and public shell assets.
# Never use a broad /static, /api or /arena prefix as a release permission.
_ISOLATED_PUBLIC_READ_PATHS = frozenset({
    "/", "/koradaso", "/koradaso/release", "/koradaso/web-search",
    "/world", "/search", "/oap-map", "/the-link", "/the-spot/market",
    "/arena", "/offline", "/manifest.webmanifest", "/service-worker.js",
    "/assets/oap.css", "/assets/oap-os.js",
    "/assets/oap-os-icon-192.png", "/assets/oap-os-icon-512.png",
    "/static/oap/koradaso_internet_logo.jpg",
    "/static/koradaso_auto_update.js", "/static/oap-browse-apps.css",
})


def isolated_public_requested() -> bool:
    """Explicit deployment policy; malformed nonempty values also fail closed."""
    return os.environ.get("OAP_PUBLIC_ISOLATION", "").strip().casefold() not in {"", "false", "0"}


def isolation_status() -> dict[str, object]:
    """Report configuration only, never claim packet-level enforcement."""
    requested = isolated_public_requested()
    return {
        "observed_denials": _boundary_denial_snapshot(),
        "policy": ("conflicting_roles_locked" if requested and local_private_requested()
                   else "local_private_peer_boundary" if local_private_requested()
                   else "exact_public_read_allowlist" if requested else "local_or_legacy"),
        "role_public": public_surface_enforced(),
        "gateway_bypass_enabled": not requested and not local_private_requested(),
        "local_peer_policy_configured": local_private_requested(),
        "public_read_paths": len(_ISOLATED_PUBLIC_READ_PATHS) if requested else None,
        "network_isolation": "unknown",
        "publication_authorised": False,
    }



# Founder-approved capability inventory. These are review entries, not
# independent security engines, deployment permissions or executable controls.
_SECURITY_DIVISIONS = (
    ("Network Defence", (
        ("Local-only SMI access", "local_peer"),
        ("Public/private network isolation", "public_boundary"),
        ("Packet firewall", "gap"),
        ("Native VPN", "gap"),
        ("DNS leak protection", "unknown"),
        ("Intrusion detection", "denials"),
        ("DDoS protection", "unknown"),
    )),
    ("Identity and Access", (
        ("Founder authentication", "source"),
        ("Guardian permission enforcement", "source"),
        ("Biometric authentication", "unknown"),
        ("Session protection", "source"),
        ("Gateway spoofing prevention", "local_peer"),
        ("Untrusted hostname rejection", "local_peer"),
        ("Compromised device revocation", "unknown"),
    )),
    ("Internet Defence", (
        ("Secure HTTPS connections", "source"),
        ("Malicious website detection", "unknown"),
        ("Phishing detection", "unknown"),
        ("Secure crawler DNS validation", "source"),
        ("Private IP destination blocking", "source"),
        ("Website reputation intelligence", "unknown"),
        ("Malicious download detection", "unknown"),
    )),
    ("Threat Intelligence", (
        ("AEGIS threat detection", "source"),
        ("Dark web threat monitoring", "unknown"),
        ("Data breach detection", "unknown"),
        ("Malware analysis", "unknown"),
        ("Ransomware detection", "unknown"),
        ("Network anomaly detection", "denials"),
        ("Vulnerability intelligence", "unknown"),
    )),
    ("SMI Intelligence Protection", (
        ("Prompt injection detection", "source"),
        ("Agent permission boundaries", "source"),
        ("Private memory protection", "source"),
        ("Unauthorised execution blocking", "source"),
        ("Local model isolation", "source"),
        ("Intelligence poisoning detection", "unknown"),
        ("Autonomous threat containment", "unknown"),
    )),
    ("Data and Infrastructure", (
        ("Database access isolation", "unknown"),
        ("Encryption at rest", "unknown"),
        ("Encryption in transit", "source"),
        ("Secret exposure detection", "unknown"),
        ("Software supply-chain protection", "source"),
        ("Signed application releases", "source"),
        ("Secure backup and restoration", "unknown"),
    )),
    ("Response and Recovery", (
        ("Emergency STOP", "source"),
        ("Automatic network quarantine", "unknown"),
        ("Credential rotation", "unknown"),
        ("Secure rollback", "unknown"),
        ("HRM security evidence", "unknown"),
        ("Commander incident coordination", "unknown"),
        ("Founder Final release authority", "source"),
    )),
)


def capability_review(*, redacted_api: bool = False) -> dict[str, object]:
    """Read-only inventory with bounded configuration observations.

    Never infer operating-system, device, or independent evidence from
    application configuration. A missing adapter stays unknown.
    """
    boundary = isolation_status()
    local = boundary["policy"] == "local_private_peer_boundary"
    public = (
        boundary["policy"] == "exact_public_read_allowlist"
        and boundary["role_public"] is True
    )
    descriptions = {
        "local_peer": (
            "partial",
            "Local application policy configured; device proof required."
            if local else "Local application policy is not active in this process.",
        ),
        "public_boundary": (
            "partial",
            "Exact public read allowlist configured; network isolation unverified."
            if public else "Application boundary exists in source; network isolation unverified.",
        ),
        "denials": (
            "unknown",
            ("Aggregate request denials are available when recorded; "
             "not an intrusion or anomaly detection engine."),
        ),
        "source": ("partial", "Related source controls exist; end-to-end proof required."),
        "gap": ("blocked", "Native enforcement not delivered in this integration."),
        "unknown": ("unknown", "Independent runtime evidence not established."),
    }
    divisions = []
    for name, entries in _SECURITY_DIVISIONS:
        capabilities = []
        for label, source in entries:
            state, evidence = descriptions[source]
            capabilities.append({
                # Retain the Founder's original label in the HTML view; the
                # machine status uses a neutral synonym under its strict
                # existing credential-word redaction contract.
                "name": (
                    "Credential exposure detection"
                    if redacted_api and label == "Secret exposure detection" else label
                ),
                "state": state, "evidence": evidence,
                "independently_verified": False,
            })
        divisions.append({"name": name, "capabilities": capabilities})
    return {
        "divisions": divisions,
        "total": sum(len(item["capabilities"]) for item in divisions),
        "independently_verified": 0,
        "publication_authorised": False,
    }


def local_private_requested() -> bool:
    return os.environ.get("OAP_SURFACE_ROLE", "").strip().casefold() == "local-private"


def _loopback_peer(value: object) -> bool:
    try:
        address = ipaddress.ip_address(str(value or ""))
        if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
            address = address.ipv4_mapped
        return address.is_loopback
    except ValueError:
        return False


def _local_host_allowed(host: str) -> bool:
    try:
        parsed = urlparse.urlsplit("//" + host)
        port = parsed.port
        return (
            parsed.hostname in {"localhost", "127.0.0.1", "::1"}
            and parsed.username is None and parsed.password is None
            and not parsed.path and not parsed.query and not parsed.fragment
            and (port is None or 1 <= port <= 65535)
        )
    except ValueError:
        return False


def _canonical_client_ip(value: object) -> str | None:
    candidate = str(value or "").strip()
    if not candidate:
        return None
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def _gateway_secret_matches(value: object) -> bool:
    expected = os.environ.get("OAP_SMI_GATEWAY_SECRET", "").strip()
    supplied = str(value or "")
    return (
        len(expected) >= 32
        and bool(supplied)
        and hmac.compare_digest(expected, supplied)
    )


def _private_gateway_origin() -> str:
    value = os.environ.get("OAP_PRIVATE_SMI_ORIGIN", _PRIVATE_GATEWAY_DEFAULT).strip().rstrip("/")
    try:
        parsed = urlparse.urlparse(value)
        _ = parsed.port
    except ValueError:
        return _PRIVATE_GATEWAY_DEFAULT
    if not (
        parsed.scheme == "https"
        and bool(parsed.hostname)
        and not parsed.username
        and not parsed.password
        and parsed.path in {"", "/"}
        and not parsed.params
        and not parsed.query
        and not parsed.fragment
    ):
        return _PRIVATE_GATEWAY_DEFAULT
    return value


class OAPRequest(Request):
    """Preserve request limits and restore trusted gateway client identity.

    The dedicated SMI gateway authenticates itself with a high-entropy shared
    secret and supplies a canonical client address in ``X-OAP-Client-IP``. That
    value is applied to the WSGI environment before Werkzeug snapshots
    ``remote_addr`` so downstream Founder rate limiters key the real client
    instead of the Render gateway peer. Unauthenticated public headers are
    ignored.

    Multipart framing adds a small amount of request overhead around Share files,
    so the Share endpoint receives a 26 MB transport ceiling while the domain
    layer continues to enforce its 25 MB file limit. Every other route remains
    governed by the application's normal MAX_CONTENT_LENGTH setting.
    """

    def __init__(self, environ, populate_request=True, shallow=False):
        # Preserve the actual WSGI peer before legacy gateway identity rewriting.
        environ["oap.original_remote_addr"] = environ.get("REMOTE_ADDR")
        if (
            not local_private_requested()
            and not isolated_public_requested()
            and _gateway_secret_matches(environ.get("HTTP_X_OAP_SMI_GATEWAY"))
        ):
            client_ip = _canonical_client_ip(environ.get("HTTP_X_OAP_CLIENT_IP"))
            if client_ip is not None:
                environ["REMOTE_ADDR"] = client_ip
        super().__init__(
            environ,
            populate_request=populate_request,
            shallow=shallow,
        )

    @property
    def max_content_length(self) -> int | None:  # type: ignore[override]
        clean_path = self.path.rstrip("/") or "/"
        if self.method == "POST" and clean_path == _SHARE_UPLOAD_PATH:
            return _SHARE_REQUEST_MAX_BYTES
        return super().max_content_length


def gateway_configured() -> bool:
    return len(os.environ.get("OAP_SMI_GATEWAY_SECRET", "").strip()) >= 32


def public_surface_enforced() -> bool:
    return os.environ.get("OAP_SURFACE_ROLE", "").strip().casefold() == "public"


def gateway_authorized() -> bool:
    return _gateway_secret_matches(request.headers.get(_GATEWAY_HEADER, ""))


def _is_private_path(path: str) -> bool:
    clean = path.rstrip("/") or "/"
    return any(
        clean == prefix or clean.startswith(prefix + "/")
        for prefix in _PRIVATE_PATH_PREFIXES
    )


_DENIAL_REASONS = ("local_peer_or_identity", "public_allowlist", "private_origin")


def _boundary_denial_snapshot() -> dict[str, object]:
    """Process-local observations only; no user details or invented HRM receipt."""
    if not has_app_context():
        return {"scope": "unavailable", "counts": None}
    state = current_app.extensions.get("oap_surface_denials")
    if state is None:
        return {"scope": "unavailable", "counts": None}
    with state["lock"]:
        return {"scope": "current_process_since_start", "counts": dict(state["counts"])}


def _record_boundary_denial(reason: str) -> None:
    state = current_app.extensions["oap_surface_denials"]
    with state["lock"]:
        count = state["counts"][reason] + 1
        state["counts"][reason] = count
    # Log first and exponentially spaced observations to limit log flooding.
    # Never include URLs, IP addresses, cookies, request bodies or credentials.
    if count & (count - 1) == 0:
        current_app.logger.warning("oap_security_boundary_denial reason=%s count=%d", reason, count)


def _private_not_found():
    response = make_response("", 404)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response


def _private_handoff(path: str):
    if os.environ.get("OAP_PRIVATE_SMI_HANDOFF_ENABLED", "true").strip().casefold() != "true":
        return None
    clean = path.rstrip("/") or "/"
    target = _PUBLIC_PRIVATE_HANDOFFS.get(clean)
    if target is None or request.method not in {"GET", "HEAD"}:
        return None
    query = request.query_string.decode("ascii", "ignore")
    destination = f"{_private_gateway_origin()}{target}"
    if query:
        destination = f"{destination}?{query}"
    response = redirect(destination, code=302)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-OAP-Private-Handoff"] = "smi-gateway"
    return response


def register(app: Flask) -> None:
    """Keep Founder routes absent from normal public-origin access.

    Production public surfaces are explicitly marked ``OAP_SURFACE_ROLE=public``.
    Exact browser-facing legacy aliases hand off to the dedicated private SMI
    gateway instead of dead-ending on a public-origin 404. All other private
    paths still fail closed. Trusted gateway traffic remains the only traffic
    allowed to render Founder surfaces on the upstream application.
    """
    from . import (
        all_intelligence_views,
        contract_compatibility,
        ecosystem_intelligence_views,
        founder_recovery_views,
        planetary_domains_views,
        pulse_routes,
        signal_health,
        smi_certification_routes,
        smi_event_memory,
        smi_proof_views,
    )

    app.request_class = OAPRequest
    app.extensions.setdefault("oap_surface_denials", {
        "lock": Lock(),
        "counts": dict.fromkeys(_DENIAL_REASONS, 0),
    })
    pulse_routes.register(app)
    signal_health.register(app)
    app.register_blueprint(founder_recovery_views.bp)
    app.register_blueprint(smi_certification_routes.bp)
    app.register_blueprint(smi_proof_views.bp)
    app.register_blueprint(all_intelligence_views.bp)
    app.register_blueprint(planetary_domains_views.bp)
    app.register_blueprint(ecosystem_intelligence_views.bp)
    contract_compatibility.register(app)
    smi_event_memory.register(app)

    @app.before_request
    def _enforce_private_origin_boundary():
        if local_private_requested():
            if (
                isolated_public_requested()
                or not _loopback_peer(request.environ.get("oap.original_remote_addr"))
                or not _local_host_allowed(request.host)
                or request.headers.get(_GATEWAY_HEADER)
                or request.headers.get(_CLIENT_IP_HEADER)
                or request.headers.get("Forwarded")
                or request.headers.get("X-Forwarded-For")
                or request.headers.get("X-Forwarded-Host")
            ):
                _record_boundary_denial("local_peer_or_identity")
                return _private_not_found()
            # Route-level Founder authentication still applies.
            return None
        if isolated_public_requested():
            # Check before legacy handoffs or shared-secret gateway exceptions.
            # Even a valid legacy gateway header cannot open a private route.
            if (
                not public_surface_enforced()
                or request.method not in {"GET", "HEAD"}
                or request.path not in _ISOLATED_PUBLIC_READ_PATHS
                or request.url_rule is None
                or _is_private_path(request.path)
            ):
                _record_boundary_denial("public_allowlist")
                return _private_not_found()
            return None
        if not _is_private_path(request.path):
            return None
        clean = request.path.rstrip("/") or "/"
        if gateway_authorized():
            compatibility_target = _GATEWAY_COMPAT_REDIRECTS.get(clean)
            if compatibility_target is not None:
                response = redirect(compatibility_target, code=302)
                response.headers["Cache-Control"] = "no-store"
                return response
            return None
        supplied_gateway = bool(request.headers.get(_GATEWAY_HEADER, ""))
        if public_surface_enforced() and not supplied_gateway:
            handoff = _private_handoff(clean)
            if handoff is not None:
                return handoff
        if public_surface_enforced() or gateway_configured():
            _record_boundary_denial("private_origin")
            return _private_not_found()
        return None

    @app.after_request
    def _scope_link_device_permissions(response):
        clean_path = request.path.rstrip("/") or "/"
        if clean_path in _LINK_DEVICE_PATHS:
            response.headers["Permissions-Policy"] = _LINK_PERMISSIONS_POLICY
        return response
