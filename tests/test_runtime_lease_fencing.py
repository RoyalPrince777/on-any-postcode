"""Regression tests for runtime lease fencing (mocked database boundary)."""
from unittest.mock import MagicMock, patch

import pytest

from mission_control import organism_runtime as runtime


@pytest.mark.parametrize("operation", ["complete", "fail"])
def test_stale_attempt_rejected_without_receipt(operation):
    job = runtime.RuntimeJob("job-1", "RUNTIME_HEARTBEAT", {}, 2, 5, "key")
    connection = MagicMock()
    connection.execute.return_value.fetchone.return_value = None
    with patch.object(runtime.postgres_db, "connect") as connect:
        connect.return_value.__enter__.return_value = connection
        store = runtime.PostgresRuntimeStore()
        with pytest.raises(runtime.RuntimeLeaseLost):
            if operation == "complete":
                store.complete(job, "worker-1", {})
            else:
                store.fail(job, "worker-1", error_code="test_error")
    sql, params = connection.execute.call_args.args
    assert "attempts=%s" in sql
    assert "lease_expires_at > clock_timestamp()" in sql
    assert params == ("job-1", "worker-1", 2)
    assert connection.execute.call_count == 1
    connection.commit.assert_not_called()


def test_lease_exception_preserves_runtime_error_compatibility():
    assert issubclass(runtime.RuntimeLeaseLost, RuntimeError)
