"""Release-source guard for optional first-party SMI gateway overlay.

These tests validate declarative boundaries only. They cannot certify VPS
credentials, HTTPS, Founder login, physical devices, or deployment.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "deploy" / "selfhost"


def test_private_smi_overlay_reuses_canonical_runtime_and_port():
    overlay = (ROOT / "compose.smi.yaml").read_text(encoding="utf-8")
    base = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    assert "image: ${OAP_RUNTIME_IMAGE:" in overlay
    assert "OAP_RUNTIME_TARGET: smi_gateway:app" in overlay
    assert 'PORT: "5000"' in overlay
    assert 'expose:\n      - "5000"' in overlay
    assert 'OAP_SMI_LOCAL_DISPATCH: "true"' in overlay
    assert 'OAP_AUTH_REQUIRED: "true"' in overlay
    assert 'OAP_LOCAL_MODE: "false"' in overlay
    assert "OAP_SMI_GATEWAY_SECRET:" in overlay
    assert "OAP_SESSION_SECRET:" in overlay
    assert "NEON_AUTH_BASE_URL:" in overlay
    assert "OAP_HUMAN_AUTHORITY_ID:" in overlay
    assert "ports:" not in overlay
    assert 'OAP_RUNTIME_TARGET: app:app' in base
    assert 'PORT: "10000"' in base
    assert '"80:80"' in base
    assert '"443:443"' in base


def test_caddy_keeps_world_and_private_smi_on_distinct_https_hostnames():
    config = (ROOT / "Caddyfile.smi").read_text(encoding="utf-8")
    original = (ROOT / "Caddyfile").read_text(encoding="utf-8")
    assert "{$OAP_DOMAIN} {" in config
    assert "{$OAP_SMI_DOMAIN} {" in config
    assert "reverse_proxy world:10000" in config
    assert "reverse_proxy smi:5000" in config
    assert "reverse_proxy world:10000" in original
    assert "X-Frame-Options DENY" in config
    assert "http://" not in config


def test_existing_deployment_stays_opt_in_and_fail_closed():
    base = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    overlay = (ROOT / "compose.smi.yaml").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "smi:" not in base
    for required in (
        "OAP_SMI_DOMAIN: ${OAP_SMI_DOMAIN:?",
        "OAP_SMI_GATEWAY_SECRET: ${OAP_SMI_GATEWAY_SECRET:?",
        "NEON_AUTH_BASE_URL: ${NEON_AUTH_BASE_URL:?",
    ):
        assert required in overlay
    assert "docker compose -f compose.yaml -f compose.smi.yaml config --quiet" in readme
    assert "does not remotely execute" in readme
