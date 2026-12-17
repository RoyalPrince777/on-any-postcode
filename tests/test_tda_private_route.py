"""Regression coverage for the canonical private TDA route."""
import ast
from pathlib import Path
from unittest.mock import patch

from app import app, web_security


def test_tda_private_assets(tmp_path, monkeypatch):
    monkeypatch.setenv("OAP_TDA_ASSET_DIR", str(tmp_path))
    assets = ("index.html", "game.js", "movement.js", "map_data.js",
              "mitcham.js", "physics.js", "ai_city.js", "map_stream.js",
              "tda_services.js", "tda_mitcham_retail.js", "vendor/babylon.js")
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



def test_tda_redmi_bundle_layout_with_private_authority(tmp_path, monkeypatch):
    """The user-confirmed Redmi bundle uses mitcham-map.js, not split movement files.

    This is a route-contract test, not a claim of device or gameplay acceptance.
    """
    private = tmp_path / "redmi-tda"
    private.mkdir()
    files = {
        "index.html": '<script src="vendor/babylon.js"></script><script src="mitcham-map.js"></script><script src="game.js"></script>',
        "game.js": "window.TDA_ROUTE_TEST = true;",
        "mitcham-map.js": "window.TDA_MAP_TEST = true;",
        "styles.css": "body { margin: 0; }",
        "manifest.webmanifest": '{"name":"TDA"}',
        "vendor/babylon.js": "window.BABYLON = {};",
    }
    for name, content in files.items():
        file = private / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content, encoding="utf-8")
    monkeypatch.setenv("OAP_TDA_ASSET_DIR", str(private))
    client = app.test_client()

    with patch.object(web_security, "current_authenticated_user", return_value=None):
        for name in files:
            assert client.get("/mission/tda/" + name).status_code == 404

    with patch.object(web_security, "current_authenticated_user", return_value=object()), patch.object(
        web_security, "private_authority_allowed", return_value=True
    ):
        for name, content in files.items():
            response = client.get("/mission/tda/" + name)
            assert response.status_code == 200, name
            if name == "manifest.webmanifest":
                import json
                manifest = json.loads(response.data)
                assert manifest["name"] == "TDA: LONDON — SECTION 12"
                assert manifest["short_name"] == "TDA: LONDON"
                assert manifest["start_url"] == "/mission/tda/"
                assert manifest["scope"] == "/mission/tda/"
                assert (private / name).read_text(encoding="utf-8") == content
            else:
                assert response.data == content.encode("utf-8"), name
            assert response.headers["Cache-Control"] == "private, no-store"
        for absent in ("movement.js", "map_data.js", "mitcham.js", "physics.js", "ai_city.js"):
            assert client.get("/mission/tda/" + absent).status_code == 404
        assert client.get("/mission/tda/../../secret.txt").status_code == 404


def test_tda_private_route_never_exposes_files_without_authority(tmp_path, monkeypatch):
    """Mouse/Guardian: authorization failures must not reveal playable assets."""
    private = tmp_path / "private-game"
    private.mkdir()
    (private / "index.html").write_text("PRIVATE_GAME_MARKER", encoding="utf-8")
    monkeypatch.setenv("OAP_TDA_ASSET_DIR", str(private))
    client = app.test_client()
    with patch.object(web_security, "current_authenticated_user", side_effect=RuntimeError("auth backend failed")):
        # Unexpected auth failures must fail closed, not return a game asset.
        try:
            response = client.get("/mission/tda/")
        except RuntimeError:
            pass  # An explicit error is fail-closed, unlike serving the asset.
        else:
            assert b"PRIVATE_GAME_MARKER" not in response.data
            assert response.status_code != 200
    with patch.object(web_security, "current_authenticated_user", return_value=object()), patch.object(
        web_security, "private_authority_allowed", return_value=False
    ):
        for path in ("/mission/tda/", "/mission/tda/index.html", "/mission/tda/game.js"):
            response = client.get(path)
            assert response.status_code == 404
            assert b"PRIVATE_GAME_MARKER" not in response.data
            assert response.headers["Cache-Control"] == "private, no-store"


def test_tda_legacy_entry_redirect_preserves_private_gate():
    client = app.test_client()
    with patch.object(web_security, "current_authenticated_user", return_value=None):
        for path in ("/arena/tda-london", "/arena/tda-london/"):
            response = client.get(path)
            assert response.status_code == 302
            assert response.headers["Location"] == "/mission/tda/"
            assert client.get(path, follow_redirects=True).status_code == 404
        assert client.get("/mission/tda/manifest.webmanifest").status_code == 404
