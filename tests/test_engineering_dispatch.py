"""Engineering dispatch authority boundary regressions."""
import unittest
from unittest.mock import patch

from mission_control.engineering_dispatch import EngineeringMission, dispatch


class EngineeringDispatchTests(unittest.TestCase):
    def test_unknown_mode_denied(self):
        with self.assertRaisesRegex(ValueError, "unsupported"):
            dispatch(EngineeringMission("mission-1", "run_shell"))

    def test_founder_action_requires_guardian_and_hrm(self):
        mission = EngineeringMission(
            "mission-1", "founder_approved_action",
            identity_id="founder", receipt_id="receipt", action_plan={},
        )
        with patch("mission_control.engineering_dispatch.founder_kernel_execution.execute_approved_action") as execute:
            with self.assertRaisesRegex(PermissionError, "guardian_hrm"):
                dispatch(mission)
            execute.assert_not_called()

    def test_approved_path_delegates_to_existing_kernel(self):
        mission = EngineeringMission(
            "mission-1", "founder_approved_action",
            identity_id="founder", receipt_id="receipt", action_plan={"request_id": "id"},
        )
        with patch("mission_control.engineering_dispatch.founder_kernel_execution.execute_approved_action", return_value={"executed": False}) as execute:
            result = dispatch(mission, guardian_passed=True, hrm_ready=True)
            execute.assert_called_once()
            self.assertFalse(result["release_approved"])
            self.assertFalse(result["commander_reviewed"])

    def test_offline_acceptance_does_not_grant_release(self):
        mission = EngineeringMission(
            "mission-2", "offline_acceptance",
            workspace="/tmp/example", revision="a" * 40,
            tests=("tests/test_example.py",),
        )
        with patch("mission_control.engineering_dispatch.run_local_acceptance", return_value={"status": "passed"}) as gate:
            result = dispatch(mission)
            gate.assert_called_once()
            self.assertFalse(result["release_approved"])
            self.assertFalse(result["commander_reviewed"])

    def test_mixed_authority_denied(self):
        mission = EngineeringMission(
            "mission-3", "offline_acceptance",
            workspace="/tmp/example", revision="a" * 40,
            tests=("tests/test_example.py",), receipt_id="receipt",
        )
        with self.assertRaisesRegex(PermissionError, "mixed_mission"):
            dispatch(mission)


if __name__ == "__main__":
    unittest.main()
