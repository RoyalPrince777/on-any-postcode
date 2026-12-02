"""Regression coverage for the canonical private TDA route."""
import ast
from pathlib import Path
from unittest.mock import patch

from app import app, web_security


def test_tda_private_assets(tmp_path, monkeypatch):
    monkeypatch.setenv("OAP_TDA_ASSET_DIR", str(tmp_path))
    assets = ("index.html", "game.js", "movement.js", "map_data.js",
              "mitcham.js", "physics.js", "ai_city.js", "vendor/babylon.js")
    for asset in assets:
        path = tmp_path / asset
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(asset, encoding="utf-8")
    client = app.test_client()
    with patch.object(web_security, "current_authenticated_user", return_value=None):
        for asset in assets:
            response = client.get("/mission/tda/" + asset)
            assert response.status_code == 404
            assert response.headers["Cache-Control"] == "private, no-store"
    with patch.object(web_security, "current_authenticated_user", return_value=object()), patch.object(web_security, "private_authority_allowed", return_value=False):
        assert client.get("/mission/tda/").status_code == 404
    with patch.object(web_security, "current_authenticated_user", return_value=object()), patch.object(web_security, "private_authority_allowed", return_value=True):
        for asset in assets:
            response = client.get("/mission/tda/" + asset)
            assert response.status_code == 200
            assert response.data == asset.encode()
            assert response.headers["Cache-Control"] == "private, no-store"
        assert client.get("/mission/tda/%2e%2e/secret.txt").status_code == 404
        assert client.get("/mission/tda/unknown.txt").status_code == 404
        monkeypatch.delenv("OAP_TDA_ASSET_DIR")
        assert client.get("/mission/tda/").status_code == 503


def test_tda_direct_startup_contract():
    tree = ast.parse((Path(__file__).resolve().parents[1] / "app.py").read_text(encoding="utf-8"))
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
             and isinstance(node.func, ast.Attribute) and node.func.attr == "run"
             and isinstance(node.func.value, ast.Name) and node.func.value.id == "app"]
    assert len(calls) == 1
    settings = {kw.arg: ast.literal_eval(kw.value) for kw in calls[0].keywords}
    assert settings == {"host": "127.0.0.1", "port": 5000, "debug": False}


def test_tda_rejects_symlink_and_application_root(tmp_path, monkeypatch):
    private = tmp_path / "private"
    private.mkdir()
    secret = tmp_path / "secret.txt"
    secret.write_text("not a game asset", encoding="utf-8")
    (private / "index.html").symlink_to(secret)
    monkeypatch.setenv("OAP_TDA_ASSET_DIR", str(private))
    client = app.test_client()
    with patch.object(web_security, "current_authenticated_user", return_value=object()), patch.object(web_security, "private_authority_allowed", return_value=True):
        response = client.get("/mission/tda/")
        assert response.status_code == 404
        assert response.headers["Cache-Control"] == "private, no-store"
        monkeypatch.setenv("OAP_TDA_ASSET_DIR", app.root_path)
        assert client.get("/mission/tda/").status_code == 503
