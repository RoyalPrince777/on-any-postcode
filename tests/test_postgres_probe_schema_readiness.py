"""Startup probes must not write before the canonical schema exists."""
from contextlib import contextmanager
from unittest.mock import Mock

import pytest

from mission_control import postgres_db, pulse_routes, signal_health


@pytest.mark.parametrize("module", [pulse_routes, signal_health])
@pytest.mark.parametrize("schema", [(None, None), ("users", None)])
def test_probe_waits_for_schema(monkeypatch, module, schema):
    connection = Mock()
    connection.execute.return_value.fetchone.return_value = schema

    @contextmanager
    def connect(**kwargs):
        yield connection

    monkeypatch.setattr(postgres_db, "configured", lambda: True)
    monkeypatch.setattr(postgres_db, "connect", connect)
    monkeypatch.setattr(module, "_probe_cache", None)
    assert module._roundtrip_probe(force=True) is False
    assert module._probe_cache is None
    connection.execute.assert_called_once_with(
        "SELECT to_regclass('users'), to_regclass('posts')"
    )
