"""Behavioural acceptance for private TDA retail injection on the real route."""
from unittest.mock import patch

from app import app, web_security


def _fixture_assets(tmp_path):
    private = tmp_path / "redmi-game"
    private.mkdir()
    original = ('<html><head><link rel="stylesheet" href="styles.css"></head><body><canvas id="world"></canvas>'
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
            assert page.count('href="/mission/tda/mobile-controls.css"') == 1
            assert page.index('<script src="game.js"></script>') < page.index(script)
            assert response.headers["Cache-Control"] == "private, no-store"
        style = client.get("/mission/tda/mobile-controls.css")
        assert style.status_code == 200
        assert style.headers["Cache-Control"] == "private, no-store"
        assert b".bottom-left" in style.data
        assert b".actions" in style.data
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
        for path in ("/mission/tda/", "/mission/tda/retail-overlay.js", "/mission/tda/mobile-controls.css"):
            response = client.get(path)
            assert response.status_code == 404
            assert response.headers["Cache-Control"] == "private, no-store"
    with patch.object(web_security, "current_authenticated_user", return_value=object()), patch.object(
        web_security, "private_authority_allowed", return_value=False
    ):
        assert client.get("/mission/tda/retail-overlay.js").status_code == 404
        assert client.get("/mission/tda/mobile-controls.css").status_code == 404
    with patch.object(web_security, "current_authenticated_user", return_value=object()), patch.object(
        web_security, "private_authority_allowed", return_value=True
    ):
        monkeypatch.delenv("OAP_TDA_ASSET_DIR")
        assert client.get("/mission/tda/retail-overlay.js").status_code == 503
        assert client.get("/mission/tda/mobile-controls.css").status_code == 503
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


def test_tda_known_redmi_hud_is_responsive_and_removes_dead_setting(tmp_path, monkeypatch):
    private, _ = _fixture_assets(tmp_path)
    original = (
        '<html><head><link rel="stylesheet" href="styles.css"></head><body>'
        '<label for="quality">Graphics resolution</label>'
        '<canvas id="world"></canvas>'
        '<div id="joystick"></div><div class="radar"></div>'
        '<button id="actionBtn">INTERACT</button>'
        '<button id="saveBtn">SAVE</button><button id="cameraBtn">CAMERA</button>'
        '<button id="menuBtn">MENU</button>'
        '<script src="game.js"></script></body></html>'
    )
    (private / "index.html").write_text(original, encoding="utf-8")
    monkeypatch.setenv("OAP_TDA_ASSET_DIR", str(private))
    with patch.object(web_security, "current_authenticated_user", return_value=object()), patch.object(
        web_security, "private_authority_allowed", return_value=True
    ):
        client = app.test_client()
        response = client.get("/mission/tda/")
        assert response.status_code == 200
        page = response.get_data(as_text=True)
        assert 'href="/mission/tda/mobile-controls.css"' in page
        assert 'Graphics resolution' not in page
        for control in ('joystick', 'actionBtn', 'saveBtn', 'cameraBtn', 'menuBtn'):
            assert 'id="' + control + '"' in page
        css = client.get("/mission/tda/mobile-controls.css")
        assert css.status_code == 200
        assert css.headers["Cache-Control"] == "private, no-store"
        assert b".joystick" in css.data
        assert b".actions" in css.data
    assert (private / "index.html").read_text(encoding="utf-8") == original


def test_tda_majestic_loader_preserves_controls_and_waits_for_ready(tmp_path, monkeypatch):
    private, _ = _fixture_assets(tmp_path)
    original = (
        "<html><head></head><body><button id='menuBtn'>MENU</button>"
        "<script>window.TDA={paused:true};"
        "const assets=['game.js'];"
        "window.dispatchEvent(new Event('tda:ready'));</script></body></html>"
    )
    (private / "index.html").write_text(original, encoding="utf-8")
    monkeypatch.setenv("OAP_TDA_ASSET_DIR", str(private))
    client = app.test_client()
    with patch.object(web_security, "current_authenticated_user", return_value=object()), patch.object(
        web_security, "private_authority_allowed", return_value=True
    ):
        response = client.get("/mission/tda/")
        assert response.status_code == 200
        page = response.get_data(as_text=True)
        assert page.count('window.addEventListener("tda:ready"') == 1
        assert page.count('/mission/tda/retail-overlay.js') == 1
        assert page.index('window.addEventListener("tda:ready"') < page.index("window.TDA={paused:true")
        assert '{once:true}' in page
        assert 'mobile-controls.css' not in page
        assert "<button id='menuBtn'>MENU</button>" in page
        assert response.headers["Cache-Control"] == "private, no-store"
    with patch.object(web_security, "current_authenticated_user", return_value=None):
        assert client.get("/mission/tda/").status_code == 404
    assert (private / "index.html").read_text(encoding="utf-8") == original


def test_tda_master_noise_cleanup_preserves_controls(tmp_path, monkeypatch):
    private, _ = _fixture_assets(tmp_path)
    original = (
        '<html><head><title>TDA: LONDON</title></head><body>'
        '<div id="hud"><b>TDA: LONDON</b><div id="status"></div></div>'
        '<p id="menu-progress"></p><button id="free">FREE ROAM</button>'
        '<button id="play">CONTINUE</button><button id="settings">SETTINGS</button>'
        "<script>window.TDA={paused:true};const assets=['game.js'];"
        "window.dispatchEvent(new Event('tda:ready'));</script></body></html>"
    )
    (private / "index.html").write_text(original, encoding="utf-8")
    monkeypatch.setenv("OAP_TDA_ASSET_DIR", str(private))
    with patch.object(web_security, "current_authenticated_user", return_value=object()), patch.object(
        web_security, "private_authority_allowed", return_value=True
    ):
        response = app.test_client().get("/mission/tda/")
        assert response.status_code == 200
        page = response.get_data(as_text=True)
        assert page.count('id="tda-clean-hud"') == 1
        assert '#game-toast:empty{display:none}' in page
        assert '<title>TDA: LONDON — SECTION 12</title>' in page
        for control in ('id="free"', 'id="play"', 'id="settings"', 'id="status"'):
            assert control in page
        assert (private / "index.html").read_text(encoding="utf-8") == original
