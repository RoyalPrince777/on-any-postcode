import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib import request
from urllib.error import HTTPError

import pytest

from mission_control import oap_inference_gateway as gateway


def test_local_transport_rejects_redirect_without_following(monkeypatch):
    hits = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            self.send_response(302)
            self.send_header("Location", "/unexpected")
            self.end_headers()

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_port}/api/tags"
        monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
        monkeypatch.setenv("NO_PROXY", "")
        with pytest.raises(HTTPError) as error:
            gateway._read_local_json(request.Request(url), timeout=1)
        assert error.value.code == 302
        assert hits == ["/api/tags"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_model_probe_fails_closed_on_invalid_list(monkeypatch):
    monkeypatch.setattr(gateway, "LOCAL_ENABLED", True)
    monkeypatch.setattr(gateway, "LOCAL_URL", "http://127.0.0.1:11434/api/chat")
    monkeypatch.setattr(gateway, "LOCAL_MODEL", "oap-core:latest")
    monkeypatch.setattr(gateway, "_read_local_json", lambda *_args, **_kw: {"models": None})
    state = gateway.probe_local(force=True)
    assert state["reachable"] is False
    assert state["model_available"] is False

@pytest.mark.parametrize("value", ["nan", "inf", "-1", "bad", "301"])
def test_generation_timeout_invalid_configuration_is_bounded(monkeypatch, value):
    monkeypatch.setenv("OAP_INFERENCE_LOCAL_TIMEOUT_SECONDS", value)
    assert gateway._generation_timeout() == 120.0


@pytest.mark.parametrize("body", [
    {"message": {"content": None}},
    {"message": {"content": {"fake": "answer"}}},
    {"message": {"content": "partial"}, "done": False},
    {"message": {"content": "answer"}, "model": "wrong-model"},
    {"response": "answer", "error": "failed"},
])
def test_local_response_rejects_invalid_generation(monkeypatch, body):
    monkeypatch.setattr(gateway, "LOCAL_MODEL", "oap-core:latest")
    with pytest.raises(RuntimeError, match="local_inference_"):
        gateway._local_response_text(body)


def test_local_generation_uses_bounded_timeout_and_valid_text(monkeypatch):
    monkeypatch.setattr(gateway, "LOCAL_ENABLED", True)
    monkeypatch.setattr(gateway, "LOCAL_URL", "http://127.0.0.1:11434/api/chat")
    monkeypatch.setattr(gateway, "LOCAL_MODEL", "oap-core:latest")
    monkeypatch.setenv("OAP_INFERENCE_LOCAL_TIMEOUT_SECONDS", "90")

    def response(req, *, timeout):
        assert req.full_url == gateway.LOCAL_URL
        assert timeout == 90.0
        return {"model": gateway.LOCAL_MODEL, "done": True,
                "message": {"content": " local answer "}}

    monkeypatch.setattr(gateway, "_read_local_json", response)
    assert gateway._call_local("test", [], {}, [], code_mode=False) == "local answer"
    assert gateway._call_local_public("test", [], {}, code_mode=False) == "local answer"

def test_private_image_uses_existing_local_inference_without_fallback(monkeypatch):
    import base64
    import json

    monkeypatch.setattr(gateway, "LOCAL_ENABLED", True)
    monkeypatch.setattr(gateway, "LOCAL_URL", "http://127.0.0.1:11434/api/chat")
    monkeypatch.setattr(gateway, "LOCAL_MODEL", "oap-core:latest")
    monkeypatch.setattr(gateway, "OFFLINE_ONLY", True)
    monkeypatch.setattr(gateway, "FALLBACK_ENABLED", True)
    image = "data:image/png;base64," + base64.b64encode(
        b"\\x89PNG\\r\\n\\x1a\\n" + b"image-bytes"
    ).decode()

    def response(req, *, timeout):
        assert timeout >= 5
        body = json.loads(req.data)
        assert body["model"] == "oap-core:latest"
        assert body["messages"][-1]["images"] == [image.split(",", 1)[1]]
        assert "images" not in body["messages"][0]
        return {"model": "oap-core:latest", "done": True,
                "message": {"content": "I see the image"}}

    monkeypatch.setattr(gateway, "_read_local_json", response)

    def forbidden(*_args, **_kwargs):
        pytest.fail("offline image must not reach a compatibility provider")

    assert gateway.generate(forbidden, "Describe", image_data=image) == "I see the image"
    assert gateway.observed_inference_route() == "local_direct"


@pytest.mark.parametrize("image", [
    "data:image/png;base64,AAAA",
    "data:image/png;base64,abc!def",
    "data:image/jpeg;base64,AAAA",
])
def test_malformed_inline_image_fails_closed(image):
    with pytest.raises(ValueError, match="invalid_local_image"):
        gateway._local_image_data(image)


def test_offline_unsupported_image_never_uses_external_provider(monkeypatch):
    monkeypatch.setattr(gateway, "OFFLINE_ONLY", True)
    monkeypatch.setattr(gateway, "LOCAL_ENABLED", True)
    monkeypatch.setattr(gateway, "LOCAL_URL", "http://127.0.0.1:11434/api/chat")
    monkeypatch.setattr(gateway, "LOCAL_MODEL", "oap-core:latest")

    def forbidden(*_args, **_kwargs):
        pytest.fail("offline image must not leave the local inference policy")

    monkeypatch.setattr(gateway.home_node_bridge, "submit_inference", forbidden)
    with pytest.raises(RuntimeError, match="first_party_inference_required"):
        gateway.generate(forbidden, "Describe", image_data="data:image/gif;base64,R0lGODlh")


def test_offline_bridge_is_forbidden_even_when_called_directly(monkeypatch):
    monkeypatch.setattr(gateway, "OFFLINE_ONLY", True)

    def forbidden(*_args, **_kwargs):
        pytest.fail("an offline request must never reach the outbound bridge")

    monkeypatch.setattr(gateway.home_node_bridge, "submit_inference", forbidden)
    with pytest.raises(RuntimeError, match="home_node_bridge_disabled"):
        gateway._call_bridge("private", [], {}, [], code_mode=False)
