"""Bounded engineering dispatch for the canonical SMI Organiser.

One mission runs an offline test gate, or one existing signed Living Kernel action.
No scheduler, new authority, hidden network calls or autonomous permission escalation.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from . import founder_kernel_execution
from .offline_engineering_acceptance import run_local_acceptance


@dataclass(frozen=True)
class EngineeringMission:
    mission_id: str
    mode: str
    workspace: str = ""
    revision: str = ""
    tests: tuple[str, ...] = ()
    identity_id: str = ""
    receipt_id: str = ""
    action_plan: dict[str, Any] | None = None


def dispatch(mission: EngineeringMission, *, commander_reviewed: bool = False,
             guardian_passed: bool = False, hrm_ready: bool = False) -> dict[str, Any]:
    """Dispatch one pre-scoped action through existing governed capabilities.

    Offline acceptance is non-consequential. Source mutation is only possible via
    the pre-existing exact-digest signed Founder Living Kernel bridge.
    Commander review is required for release, not invented by this dispatcher.
    """
    if not isinstance(mission, EngineeringMission):
        raise TypeError("canonical_engineering_mission_required")
    if not isinstance(mission.mission_id, str) or not 1 <= len(mission.mission_id) <= 120:
        raise ValueError("invalid_mission_id")
    if mission.mode == "offline_acceptance":
        if mission.action_plan is not None or mission.receipt_id or mission.identity_id:
            raise PermissionError("mixed_mission_authority_forbidden")
        result = run_local_acceptance(
            workspace=mission.workspace,
            expected_revision=mission.revision,
            tests=mission.tests,
        )
        return {
            "mission_id": mission.mission_id,
            "dispatch_mode": mission.mode,
            "execution": result,
            "commander_reviewed": False,
            "guardian_passed": False,
            "hrm_ready": False,
            "release_approved": False,
            "human_authority_final": True,
        }
    if mission.mode == "founder_approved_action":
        if mission.tests or mission.workspace or mission.revision:
            raise PermissionError("mixed_mission_authority_forbidden")
        if guardian_passed is not True or hrm_ready is not True:
            raise PermissionError("guardian_hrm_gate_required")
        if not mission.identity_id or not mission.receipt_id or not isinstance(mission.action_plan, dict):
            raise PermissionError("signed_founder_action_required")
        # This existing bridge checks human identity, receipt signature, exact
        # ActionPlan digest, sovereign policy and replay prevention itself.
        result = founder_kernel_execution.execute_approved_action(
            identity_id=mission.identity_id,
            receipt_id=mission.receipt_id,
            plan_payload=mission.action_plan,
        )
        return {
            "mission_id": mission.mission_id,
            "dispatch_mode": mission.mode,
            "execution": result,
            "commander_reviewed": False,
            "guardian_passed": guardian_passed,
            "hrm_ready": hrm_ready,
            "release_approved": False,
            "human_authority_final": True,
        }
    raise ValueError("unsupported_engineering_dispatch_mode")
