import json
from unittest.mock import Mock

import pytest

from scripts import oap_home_node_supervisor as supervisor


def test_state_write_is_atomic(tmp_path, monkeypatch):
    monkeypatch.setattr(supervisor, "STATE_DIR", tmp_path)
    monkeypatch.setattr(supervisor, "STATE_FILE", tmp_path / "workers.json")
    supervisor._write_state(None, None)
    original = supervisor.STATE_FILE.read_bytes()
    def fail_replace(*args):
        raise OSError("interrupted")
    monkeypatch.setattr(supervisor.os, "replace", fail_replace)
    with pytest.raises(OSError):
        supervisor._write_state(None, None)
    assert supervisor.STATE_FILE.read_bytes() == original
    assert json.loads(original)["organism_pid"] is None
    assert list(tmp_path.iterdir()) == [supervisor.STATE_FILE]


def test_partial_startup_cleans_up_worker(monkeypatch):
    child = Mock()
    child.poll.return_value = None
    monkeypatch.setattr(supervisor, "_required", lambda: None)
    monkeypatch.setattr(supervisor.signal, "signal", lambda *args: None)
    monkeypatch.setattr(supervisor, "_spawn_organism", lambda: child)
    monkeypatch.setattr(supervisor, "_spawn_inference", Mock(side_effect=OSError("spawn")))
    state = Mock()
    monkeypatch.setattr(supervisor, "_write_state", state)
    with pytest.raises(OSError):
        supervisor.run()
    child.terminate.assert_called_once()
    child.wait.assert_called_once_with(timeout=10)
    state.assert_called_once_with(None, None)
