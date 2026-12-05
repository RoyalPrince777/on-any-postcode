"""Bounded contract checks for the single canonical OAP World Market ingress.

Static configuration tests are not a deployed port-5000 acceptance receipt.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = (ROOT / "deploy/selfhost/compose.yaml").read_text(encoding="utf-8")
CADDY = (ROOT / "deploy/selfhost/Caddyfile").read_text(encoding="utf-8")
RUNTIME = (ROOT / "Dockerfile.runtime").read_text(encoding="utf-8")


def test_market_port_is_opt_in_and_preserves_existing_world_default():
    assert COMPOSE.count("${OAP_INTERNAL_PORT:-10000}") == 3
    assert 'PORT: "${OAP_INTERNAL_PORT:-10000}"' in COMPOSE
    assert 'OAP_INTERNAL_PORT: "${OAP_INTERNAL_PORT:-10000}"' in COMPOSE
    assert '      - "${OAP_INTERNAL_PORT:-10000}"' in COMPOSE
    assert "OAP_RUNTIME_TARGET: app:app" in COMPOSE
    assert 'exec gunicorn' in RUNTIME and '${PORT:-10000}' in RUNTIME


def test_market_routes_remain_behind_same_https_edge_without_port_publish():
    assert "reverse_proxy world:{$OAP_INTERNAL_PORT}" in CADDY
    assert '      - "443:443"' in COMPOSE
    assert '      - "80:80"' in COMPOSE
    assert "      - \"5000:5000\"" not in COMPOSE
    world = COMPOSE.split("\n  world:\n", 1)[1]
    assert "\n    ports:" not in world
    assert 'OAP_AUTH_REQUIRED: "true"' in world
    assert "OAP_PRIMARY_DATABASE_URL: ${OAP_PRIMARY_DATABASE_URL:" in world


def test_no_market_duplicate_service_or_sika_activation():
    assert "\n  market:" not in COMPOSE
    assert "\n  sika:" not in COMPOSE
    assert "market_storefront" not in COMPOSE
    assert "SIKA" not in CADDY
