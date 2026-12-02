"""Behavioural acceptance for private TDA retail injection on the real route."""
from pathlib import Path
from unittest.mock import patch

from app import app, web_security


def _fixture_assets(tmp_path):
    private = tmp_path / "redmi-game"
    private.mkdir()
    original = ('<html><body><canvas id="world"></canvas>'
                '<script src="vendor/babylon.js"></script>'
                '<script src="mitcham-map.js"></script>'
                '<script src="game.js"></script></body></html>')
    (private / "index.html").write_text(original, encoding="utf-8")
    (private / "game.js").write_text("window.OLD_GAME_CONTROL = true;", encoding="utf-8")
    (private / "mitcham-map.js").write_text("window.MITCHAM = {buildings:[]};", encoding="utf-8")
    return private, original


def test_tda_authenticates_overlay_and_injects_into_index_without_rewriting(tmp_path, monkeypatch):
    private, original = _fixture_assets(tmp_path)
    monkeypatch.setenv("OAP_TDA_ASSET_DIR", str(private))
    client = app.test_client()
    with patch.object(web_security, "current_authenticated_user", return_value=object()), patch.object(
        web_security, "private_authority_allowed", return_value=True
    ):
        for path in ("/mission/tda/", "/mission/tda/index.html"):
            response = client.get(path)
            assert response.status_code == 200
            page = response.get_data(as_text=True)
            script = '<script src="/mission/tda/retail-overlay.js"></script>'
            assert page.count(script) == 1
            assert page.index('<script src="game.js"></script>') < page.index(script)
            assert response.headers["Cache-Control"] == "private, no-store"
        overlay = client.get("/mission/tda/retail-overlay.js")
        assert overlay.status_code == 200
        assert overlay.headers["Cache-Control"] == "private, no-store"
        assert b"OAP_TDA_RETAIL" in overlay.data
        assert b"entranceEnabled:false" in overlay.data
        assert client.get("/mission/tda/game.js").data == b"window.OLD_GAME_CONTROL = true;"
        assert client.get("/mission/tda/mitcham-map.js").data == b"window.MITCHAM = {buildings:[]};"
    assert (private / "index.html").read_text(encoding="utf-8") == original


def test_tda_retail_assets_fail_closed_without_auth_or_private_root(tmp_path, monkeypatch):
    private, _ = _fixture_assets(tmp_path)
    monkeypatch.setenv("OAP_TDA_ASSET_DIR", str(private))
    client = app.test_client()
    with patch.object(web_security, "current_authenticated_user", return_value=None):
        for path in ("/mission/tda/", "/mission/tda/retail-overlay.js"):
            response = client.get(path)
            assert response.status_code == 404
            assert response.headers["Cache-Control"] == "private, no-store"
    with patch.object(web_security, "current_authenticated_user", return_value=object()), patch.object(
        web_security, "private_authority_allowed", return_value=False
    ):
        assert client.get("/mission/tda/retail-overlay.js").status_code == 404
    with patch.object(web_security, "current_authenticated_user", return_value=object()), patch.object(
        web_security, "private_authority_allowed", return_value=True
    ):
        monkeypatch.delenv("OAP_TDA_ASSET_DIR")
        assert client.get("/mission/tda/retail-overlay.js").status_code == 503
        monkeypatch.setenv("OAP_TDA_ASSET_DIR", app.root_path)
        assert client.get("/mission/tda/retail-overlay.js").status_code == 503


def test_tda_index_without_known_game_contract_is_not_mutated(tmp_path, monkeypatch):
    private = tmp_path / "unknown-game"
    private.mkdir()
    (private / "index.html").write_text("<html><body>UNKNOWN</body></html>", encoding="utf-8")
    monkeypatch.setenv("OAP_TDA_ASSET_DIR", str(private))
    with patch.object(web_security, "current_authenticated_user", return_value=object()), patch.object(
        web_security, "private_authority_allowed", return_value=True
    ):
        response = app.test_client().get("/mission/tda/")
    assert response.status_code == 200
    assert response.get_data(as_text=True) == "<html><body>UNKNOWN</body></html>"
