"""Worker-loop regression tests with controlled store and handler boundaries."""
from unittest.mock import MagicMock

import pytest

from mission_control import organism_worker as worker
from mission_control.organism_runtime import RuntimeJob, RuntimeLeaseLost


@pytest.mark.parametrize("mode", ["stale_complete", "stale_fail", "retry", "unexpected"])
def test_worker_loop(monkeypatch, mode):
    store = MagicMock()
    store.worker_state.return_value = "ACTIVE"
    stop = MagicMock()
    stop.is_set.side_effect = [False, False, True]
    jobs = [RuntimeJob(str(i), "RUNTIME_HEARTBEAT", {}, 1, 5, str(i))
            for i in (1, 2)]
    store.claim.side_effect = jobs
    handler = MagicMock(return_value={"consequential_action": False})
    if mode == "stale_complete":
        store.complete.side_effect = [RuntimeLeaseLost("expired"), None]
    elif mode in ("stale_fail", "retry", "unexpected"):
        handler.side_effect = [ValueError("handler error"), {"consequential_action": False}]
        if mode == "stale_fail":
            store.fail.side_effect = RuntimeLeaseLost("expired")
        elif mode == "unexpected":
            store.fail.side_effect = RuntimeError("database failure")
        else:
            store.fail.return_value = "RETRY"
    monkeypatch.setattr(worker, "PostgresRuntimeStore", lambda: store)
    monkeypatch.setattr(worker, "runtime_status", lambda: {"schema_ready": True})
    monkeypatch.setattr(worker.threading, "Event", lambda: stop)
    monkeypatch.setattr(worker.signal, "signal", lambda *args: None)
    monkeypatch.setattr(worker, "_worker_id", lambda: "test-worker")
    monkeypatch.setattr(worker, "HANDLERS", {"RUNTIME_HEARTBEAT": handler})
    log = MagicMock()
    monkeypatch.setattr(worker, "_log", log)
    for module in (worker.autonomy_levels, worker.oap_core_autonomy,
                   worker.smi_runtime_autonomy, worker.organism_autonomy):
        monkeypatch.setattr(module, "status", lambda: {})
    monkeypatch.setattr(worker.autonomy_levels, "evaluate_runtime_job",
                        lambda _: {"allowed": True, "configured_level": "A3",
                                   "supervision_required": False})
    if mode == "unexpected":
        with pytest.raises(RuntimeError, match="database failure"):
            worker.run()
        assert store.claim.call_count == 1
    else:
        assert worker.run() == 0
        assert store.claim.call_count == 2
        assert store.complete.call_args.args[0] == jobs[1]
        events = [call.args[0] for call in log.call_args_list]
        assert events.count("runtime_job_succeeded") == 1
        if mode.startswith("stale"):
            assert events.count("runtime_job_lease_lost") == 1
        if mode == "stale_complete":
            store.fail.assert_not_called()
        if mode == "retry":
            store.fail.assert_called_once_with(jobs[0], "test-worker", error_code="valueerror")
            assert "runtime_job_failed" in events
    assert store.heartbeat.call_args.kwargs["status"] == "STOPPED"
