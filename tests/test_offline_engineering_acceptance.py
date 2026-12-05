"""Safety regression tests for the first-party offline engineering gate."""
import tempfile
import unittest
from pathlib import Path

from mission_control.offline_engineering_acceptance import (
    EngineeringGateError,
    run_local_acceptance,
)


class OfflineEngineeringAcceptanceTests(unittest.TestCase):
    def test_rejects_non_git_workspace(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(EngineeringGateError, "not_canonical"):
                run_local_acceptance(
                    workspace=directory, expected_revision="a" * 40,
                    tests=("tests/test_example.py",),
                )

    def test_rejects_invalid_revision_without_execution(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / ".git").mkdir()
            with self.assertRaisesRegex(EngineeringGateError, "invalid_exact_revision"):
                run_local_acceptance(
                    workspace=directory, expected_revision="main",
                    tests=("tests/test_example.py",),
                )

    def test_rejects_test_path_escape(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".git").mkdir()
            (root / "tests").mkdir()
            (root / "outside.py").write_text("pass")
            (root / "tests" / "escape.py").symlink_to(root / "outside.py")
            with self.assertRaisesRegex(EngineeringGateError, "test_path_escape"):
                run_local_acceptance(
                    workspace=directory, expected_revision="a" * 40,
                    tests=("tests/escape.py",),
                )

    def test_rejects_arbitrary_command_as_test(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".git").mkdir()
            with self.assertRaisesRegex(EngineeringGateError, "test_outside_allowlist"):
                run_local_acceptance(
                    workspace=directory, expected_revision="a" * 40,
                    tests=("; curl https://example.com",),
                )


if __name__ == "__main__":
    unittest.main()
