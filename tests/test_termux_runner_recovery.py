import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest


@pytest.mark.skipif(not shutil.which("flock") or not shutil.which("bash"), reason="requires Linux shell tools")
def test_runner_restarts_and_excludes_duplicate(tmp_path):
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    executable = repo / ".venv" / "bin" / "python"
    executable.parent.mkdir(parents=True)
    count = tmp_path / "count"
    executable.write_text(
        '#!/bin/bash\necho run >> "$COUNT"\n'
        'if [[ $(wc -l < "$COUNT") == 1 ]]; then exit 1; fi\n'
        'exit 0\n'
    )
    executable.chmod(0o700)
    env_file = tmp_path / "env"
    env_file.touch()
    env = {
        **os.environ,
        "OAP_HOME_REPO": str(repo),
        "OAP_HOME_ENV": str(env_file),
        "OAP_HOME_VENV": str(repo / ".venv"),
        "OAP_HOME_STATE": str(tmp_path / "state"),
        "COUNT": str(count),
    }
    runner = Path(__file__).resolve().parents[1] / "scripts" / "termux_home_node_run.sh"
    with subprocess.Popen(["bash", str(runner)], env=env) as first:
        try:
            deadline = time.monotonic() + 5
            while not count.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            assert count.exists()
            duplicate = subprocess.run(
                ["bash", str(runner)], env=env, capture_output=True, timeout=5, check=True
            )
            assert b"already supervised" in duplicate.stderr
            assert first.wait(timeout=15) == 0
            assert count.read_text().splitlines() == ["run", "run"]
        finally:
            if first.poll() is None:
                first.terminate()
