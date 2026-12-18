"""Canonical governed SMI autonomy levels and bounded A3/A4 runtime policy.

A1 to A7 are operating levels of the single Sovereign Megaverse Intelligence
brain. They are not agents, products, brains or separate systems. Only A3/A4 have
runtime policy here, and those actions remain pre-authorised, reversible,
audited, fail-closed and non-consequential. A5, A6 and A7 remain locked until
real evidence satisfies their gates. Human Authority remains final at every level.
"""
from __future__ import annotations

import os

from .organism_runtime import ALLOWED_JOB_TYPES

AUTONOMY_LEVELS = {
    "A1": "Manual support",
    "A2": "Guided assistance",
    "A3": "Bounded tool support",
    "A4": "Supervised autonomy",
    "A5": "Governed operational preparation",
    "A6": "Governed operational execution",
    "A7": "Certified organism-scale autonomy",
}

# A0 existed before the A1-A7 constitutional lock. Keep it only as a fail-closed
# compatibility input and map it to A1 rather than exposing a second ladder.
LEGACY_LEVEL_ALIASES = {"A0": "A1"}
DEFAULT_AUTONOMY_LEVEL = "A3"
INVALID_AUTONOMY_FALLBACK = "A2"
A3_PILOT_ACTIONS = frozenset({"RUNTIME_HEARTBEAT", "RUNTIME_HEALTH_PROBE", "ENGINEERING_ACCEPTANCE"})
# A4 multi-step workflows remain on the original maintenance-only contract.
# A3 adds one explicitly Founder-requested non-writing acceptance job.
A4_WORKFLOW_ACTIONS = frozenset({"RUNTIME_HEARTBEAT", "RUNTIME_HEALTH_PROBE"})
A4_CHECKPOINT_EVERY = 3
A4_MAX_WORKFLOW_STEPS = 21
A4_REQUIRES_SUPERVISION = True
A5_ENABLED = os.environ.get("OAP_A5_ENABLED", "false").strip().lower() in {"1", "true", "yes"}
A6_ENABLED = os.environ.get("OAP_A6_ENABLED", "false").strip().lower() in {"1", "true", "yes"}
A6_MATRIX_CONTROL = os.environ.get("OAP_A6_MATRIX_CONTROL", "false").strip().lower() in {"1", "true", "yes"}
A7_ENABLED = False
A6_EXECUTION_ACTIONS = frozenset(
    {
        "ROUTE_MATRIX_CAPTURE",
        "PRIVATE_GUARD_CAPTURE",
        "ATLAS_SOURCE_HEALTH_CAPTURE",
        "DIRECT_REQUEST_DRAFT",
        "SUPPLIER_READINESS_CHECK",
        "INVENTORY_READINESS_CHECK",
        "HRM_RECEIPT_STEP",
        "ROLLBACK_PACK_CAPTURE",
    }
)

A5_PREPARATION_ACTIONS = frozenset(
    {
        "PROOF_PACK",
        "ROLLBACK_PLAN",
        "DEPLOY_PLAN",
        "GAP_ANALYSIS",
        "WAR_ROOM_PACK",
    }
)

A5_REQUIREMENTS = (
    "independent proof runner results",
    "Guardian pass",
    "Green Gate pass",
    "HRM receipts",
    "Founder approval",
    "rollback path",
    "live observability",
    "strict capability allowlist",
)
A6_REQUIREMENTS = A5_REQUIREMENTS + (
    "explicit operation-level Human Authority approval",
    "operation-specific rollback proof",
    "consequential action receipt chain",
)
A7_REQUIREMENTS = A6_REQUIREMENTS + (
    "external audit",
    "legal and compliance proof",
    "emergency halt proof",
    "public/private boundary proof",
    "constitutional review",
)

FORBIDDEN_DOMAINS = frozenset(
    {
        "money_or_value_transfer",
        "destructive_data_change",
        "production_database_migration",
        "identity_or_permission_change",
        "security_or_auth_change",
        "real_world_dispatch",
        "public_publishing",
        "unreviewed_code_deploy",
        "self_permission_change",
        "self_constitution_change",
    }
)
# Compatibility alias retained for existing callers/tests.
A3_FORBIDDEN_DOMAINS = FORBIDDEN_DOMAINS


def configured_level() -> str:
    """Return the configured canonical level; invalid values fail closed to A2."""
    raw = os.environ.get("OAP_AUTONOMY_LEVEL")
    if raw is None or not raw.strip():
        return DEFAULT_AUTONOMY_LEVEL
    level = raw.strip().upper()
    level = LEGACY_LEVEL_ALIASES.get(level, level)
    return level if level in AUTONOMY_LEVELS else INVALID_AUTONOMY_FALLBACK


def evaluate_runtime_job(job_type: str) -> dict[str, object]:
    """Evaluate one runtime action under the configured A3/A4 policy."""
    normalized = str(job_type).strip().upper()
    level = configured_level()
    # One bounded, non-consequential engineering acceptance action, not source writes.
    allowlisted = normalized in (A3_PILOT_ACTIONS | {"ENGINEERING_ACCEPTANCE"}) and normalized in ALLOWED_JOB_TYPES
    bounded_level = level in {"A3", "A4"}
    allowed = bounded_level and allowlisted
    if allowed:
        reason = "allowed"
    elif level not in {"A3", "A4"}:
        reason = "bounded_runtime_autonomy_not_enabled"
    else:
        reason = "action_not_bounded_allowlisted"
    return {
        "configured_level": level,
        "requested_level": level,
        "action_type": normalized,
        "allowed": allowed,
        "reason": reason,
        "pre_authorised": allowlisted,
        "reversible_required": True,
        "audit_required": True,
        "fail_closed": True,
        "supervision_required": level == "A4",
        "a4_workflow_eligible": bool(level == "A4" and allowlisted),
        "consequential_action_allowed": False,
        "human_authority_final": True,
    }


def evaluate_a3_runtime_job(job_type: str) -> dict[str, object]:
    """Compatibility wrapper for callers that still use the A3 function name."""
    decision = evaluate_runtime_job(job_type)
    if decision["allowed"]:
        reason = "allowed"
    elif configured_level() not in {"A3", "A4"}:
        reason = "a3_not_enabled"
    else:
        reason = "action_not_a3_allowlisted"
    return {**decision, "requested_level": "A3", "reason": reason}


def evaluate_a4_workflow(action_types: object, *, supervised: bool = True) -> dict[str, object]:
    """Validate a bounded A4 workflow without granting new execution authority."""
    if isinstance(action_types, str):
        actions = (action_types.strip().upper(),)
    else:
        try:
            actions = tuple(str(item).strip().upper() for item in action_types)  # type: ignore[arg-type]
        except TypeError:
            actions = ()
    actions = tuple(item for item in actions if item)
    level = configured_level()
    within_size = 1 <= len(actions) <= A4_MAX_WORKFLOW_STEPS
    all_allowlisted = bool(actions) and all(
        item in A4_WORKFLOW_ACTIONS and item in ALLOWED_JOB_TYPES for item in actions
    )
    allowed = bool(
        level == "A4"
        and supervised is True
        and within_size
        and all_allowlisted
    )
    if allowed:
        reason = "allowed"
    elif level != "A4":
        reason = "a4_not_enabled"
    elif supervised is not True:
        reason = "a4_supervision_required"
    elif not within_size:
        reason = "a4_workflow_size_out_of_bounds"
    else:
        reason = "a4_workflow_contains_unapproved_action"
    return {
        "configured_level": level,
        "requested_level": "A4",
        "allowed": allowed,
        "reason": reason,
        "steps": actions,
        "step_count": len(actions),
        "max_steps": A4_MAX_WORKFLOW_STEPS,
        "checkpoint_every": A4_CHECKPOINT_EVERY,
        "supervision_required": True,
        "audit_required": True,
        "reversible_required": True,
        "dynamic_permission_expansion_allowed": False,
        "consequential_action_allowed": False,
        "human_authority_final": True,
    }


def level_ladder() -> tuple[dict[str, object], ...]:
    """Return the canonical A1-A7 ladder with truthful lock state."""
    configured = configured_level()
    order = tuple(AUTONOMY_LEVELS)
    rows: list[dict[str, object]] = []
    for level in order:
        if level in {"A1", "A2"}:
            state = "supported"
        elif level == "A3":
            state = "bounded_policy_ready"
        elif level == "A4":
            state = "live_governed" if configured == "A4" else "policy_ready"
        elif level == "A5":
            if A5_ENABLED and configured in {"A5", "A6"}:
                state = "governed_preparation"
            else:
                state = "locked_ready_boundary"
        elif level == "A6":
            state = (
                "matrix_governed_execution"
                if A6_ENABLED and A6_MATRIX_CONTROL and configured == "A6"
                else "future_locked"
            )
        else:
            state = "constitutional_locked"
        rows.append(
            {
                "level": level,
                "name": AUTONOMY_LEVELS[level],
                "state": state,
                "configured": level == configured,
                "execution_authority_expanded": False,
            }
        )
    return tuple(rows)


def status() -> dict[str, object]:
    """Return autonomy policy state without claiming unobserved worker execution."""
    level = configured_level()
    pilot_actions = tuple(sorted(A3_PILOT_ACTIONS & ALLOWED_JOB_TYPES))
    a3_ready = bool(pilot_actions == tuple(sorted(A3_PILOT_ACTIONS)))
    a4_ready = bool(a3_ready and A4_WORKFLOW_ACTIONS <= A3_PILOT_ACTIONS)
    return {
        "component": "OAP SMI Autonomy",
        "configured_level": level,
        "canonical_levels": level_ladder(),
        "a3_policy_ready": a3_ready,
        "a3_execution_enabled": level in {"A3", "A4"},
        "a3_pilot_actions": pilot_actions,
        "a4_policy_ready": a4_ready,
        "a4_enabled": level == "A4" and a4_ready,
        "a4_workflow_actions": tuple(sorted(A4_WORKFLOW_ACTIONS)),
        "a4_checkpoint_every": A4_CHECKPOINT_EVERY,
        "a4_max_workflow_steps": A4_MAX_WORKFLOW_STEPS,
        "a4_supervision_required": A4_REQUIRES_SUPERVISION,
        "a4_expands_action_authority": False,
        "a5_enabled": bool(A5_ENABLED and level in {"A5", "A6"}),
        "a5_preparation_actions": tuple(sorted(A5_PREPARATION_ACTIONS)),
        "a5_execution_authority_expanded": False,
        "a6_enabled": bool(A6_ENABLED and level == "A6"),
        "a6_matrix_control": bool(A6_MATRIX_CONTROL and level == "A6"),
        "a6_execution_actions": tuple(sorted(A6_EXECUTION_ACTIONS)),
        "a6_execution_is_operation_gated": True,
        "a7_enabled": A7_ENABLED,
        "a5_requirements": A5_REQUIREMENTS,
        "a6_requirements": A6_REQUIREMENTS,
        "a7_requirements": A7_REQUIREMENTS,
        "forbidden_domains": tuple(sorted(FORBIDDEN_DOMAINS)),
        "consequential_action_allowed": False,
        "self_permission_change_allowed": False,
        "self_constitution_change_allowed": False,
        "human_authority_final": True,
        "runtime_proof_required": True,
        "authority_moves_with_level": False,
    }


def evaluate_a5_preparation(action_type: object) -> dict[str, object]:
    """Allow preparation-only A5 work without granting execution authority."""

    action = str(action_type or "").strip().upper()
    enabled = bool(A5_ENABLED and configured_level() == "A5")
    allowlisted = action in A5_PREPARATION_ACTIONS
    allowed = bool(enabled and allowlisted)
    if allowed:
        reason = "allowed_preparation_only"
    elif not enabled:
        reason = "a5_not_enabled"
    else:
        reason = "action_not_a5_preparation_allowlist"
    return {
        "configured_level": configured_level(),
        "requested_level": "A5",
        "action_type": action,
        "allowed": allowed,
        "reason": reason,
        "preparation_only": True,
        "execution_granted": False,
        "consequential_action_allowed": False,
        "dynamic_permission_expansion_allowed": False,
        "human_authority_final": True,
    }


def evaluate_a6_operation(
    action_type: object,
    *,
    founder_approved: bool,
    guardian_pass: bool,
    green_gate_pass: bool,
    rollback_proven: bool,
    receipt_chain_ready: bool,
    matrix_precheck_pass: bool,
) -> dict[str, object]:
    """Evaluate one A6 operation without bypassing per-operation governance."""

    action = str(action_type or "").strip().upper()
    level = configured_level()
    enabled = bool(A6_ENABLED and A6_MATRIX_CONTROL and level == "A6")
    allowlisted = action in A6_EXECUTION_ACTIONS
    controls = {
        "founder_approved": founder_approved is True,
        "guardian_pass": guardian_pass is True,
        "green_gate_pass": green_gate_pass is True,
        "rollback_proven": rollback_proven is True,
        "receipt_chain_ready": receipt_chain_ready is True,
        "matrix_precheck_pass": matrix_precheck_pass is True,
    }
    allowed = bool(enabled and allowlisted and all(controls.values()))
    if allowed:
        reason = "allowed_matrix_governed_operation"
    elif not enabled:
        reason = "a6_matrix_execution_not_enabled"
    elif not allowlisted:
        reason = "action_not_a6_allowlist"
    else:
        reason = "operation_governance_incomplete"
    return {
        "configured_level": level,
        "requested_level": "A6",
        "action_type": action,
        "allowed": allowed,
        "reason": reason,
        "matrix_control_required": True,
        "matrix_postcheck_required": True,
        "controls": controls,
        "audit_required": True,
        "rollback_required": True,
        "hrm_receipt_required": True,
        "dynamic_permission_expansion_allowed": False,
        "forbidden_domain_bypass_allowed": False,
        "self_permission_change_allowed": False,
        "self_constitution_change_allowed": False,
        "human_authority_final": True,
    }
