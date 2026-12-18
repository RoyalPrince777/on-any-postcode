"""Whole-organism bounded autonomy for the OAP Digital Organism.

The Digital Organism may autonomously observe its architecture and operational
readiness, detect coherence drift, review safe recovery needs and formulate
growth proposals. It never gains independent authority to approve, deploy,
spend, dispatch, publish, migrate production data or cross any other
consequential edge.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from oap.smi.autonomy import SMIAutonomyEngine

from . import oap_core_autonomy, product_cores, routing
from .movement_operations import movement_schema_status
from .organism import (
    BLOCKED_CONSEQUENTIAL_ACTIONS,
    BODY_ORGANS,
    ORGANISM_SIGNAL_PATH,
    ORGANISM_SYSTEMS,
    PHYSIOLOGY_SYSTEMS,
    SAFE_AUTONOMY_ACTIONS,
    SMI_REGIONS,
    validate_architecture,
)
from .organism_runtime import runtime_status

AUTONOMY_MODE = "BOUNDED_AUTONOMOUS"


def _safe_snapshot(
    reader: Callable[[], dict[str, Any]], *, error_code: str
) -> dict[str, Any]:
    try:
        value = reader()
    except Exception:  # noqa: BLE001 - organism degrades to observation failure.
        return {"ready": False, "error": error_code}
    return dict(value) if isinstance(value, dict) else {"ready": False, "error": error_code}


def status() -> dict[str, Any]:
    """Return the whole-organism autonomy boundary without performing work."""
    return {
        "component": "OAP Digital Organism Autonomy",
        "mode": AUTONOMY_MODE,
        "configured": True,
        "body_organs": len(BODY_ORGANS),
        "signal_path": ORGANISM_SIGNAL_PATH,
        "safe_autonomy_actions": SAFE_AUTONOMY_ACTIONS,
        "blocked_consequential_actions": BLOCKED_CONSEQUENTIAL_ACTIONS,
        "automatic_observation": True,
        "automatic_cross_organ_coherence": True,
        "automatic_recovery_review": True,
        "automatic_growth_proposals": True,
        "independent_approval": False,
        "independent_execution": False,
        "independent_apply": False,
        "human_authority_final": True,
    }


def observe() -> dict[str, Any]:
    """Read the organism's current architecture and operational readiness."""
    architecture = validate_architecture()
    runtime = _safe_snapshot(runtime_status, error_code="runtime_status_unavailable")
    products = _safe_snapshot(
        product_cores.product_core_schema_status,
        error_code="product_core_status_unavailable",
    )
    movement = _safe_snapshot(
        movement_schema_status,
        error_code="movement_status_unavailable",
    )
    routing_state = _safe_snapshot(routing.status, error_code="routing_status_unavailable")
    oap_core = _safe_snapshot(
        oap_core_autonomy.status,
        error_code="oap_core_autonomy_status_unavailable",
    )
    smi = SMIAutonomyEngine().status()

    organs = tuple(
        {
            "id": organ["id"],
            "name": organ["name"],
            "anatomy": organ["anatomy"],
            "safe_autonomy": organ["safe_autonomy"],
            "gated_edges": organ["gated_edges"],
            "human_authority_final": organ["human_authority_final"],
        }
        for organ in BODY_ORGANS
    )
    return {
        "kind": "organism_observation",
        "architecture_ready": bool(architecture.get("passed")),
        "runtime_schema_ready": bool(runtime.get("schema_ready")),
        "runtime_worker_fresh": bool(runtime.get("worker_fresh")),
        "runtime_job_receipt_verified": runtime.get("job_receipt_verified") is True,
        "product_cores_ready": bool(products.get("schema_ready")),
        "movement_ready": bool(movement.get("schema_ready")),
        "routing_production_ready": bool(routing_state.get("production_ready")),
        "oap_core_autonomy_ready": bool(oap_core.get("configured")),
        "smi_autonomy_ready": bool(smi.get("configured")),
        "body_organs": organs,
        "read_only": True,
        "consequential_action": False,
    }


def coherence_review(observation: dict[str, Any] | None = None) -> dict[str, Any]:
    """Detect drift across anatomy, runtime and body-system foundations."""
    evidence = observe() if observation is None else observation
    issues: list[str] = []
    if evidence.get("architecture_ready") is not True:
        issues.append("architecture_not_coherent")
    if evidence.get("runtime_schema_ready") is not True:
        issues.append("runtime_schema_not_ready")
    if evidence.get("runtime_worker_fresh") is not True:
        issues.append("runtime_worker_not_fresh")
    if evidence.get("runtime_job_receipt_verified") is not True:
        issues.append("runtime_job_receipt_unverified")
    if evidence.get("product_cores_ready") is not True:
        issues.append("product_cores_not_ready")
    if evidence.get("movement_ready") is not True:
        issues.append("movement_schema_not_ready")
    if evidence.get("routing_production_ready") is not True:
        issues.append("routing_not_production_ready")
    if evidence.get("oap_core_autonomy_ready") is not True:
        issues.append("oap_core_autonomy_not_ready")
    if evidence.get("smi_autonomy_ready") is not True:
        issues.append("smi_autonomy_not_ready")

    organs = evidence.get("body_organs", ())
    expected_ids = {organ["id"] for organ in BODY_ORGANS}
    if not isinstance(organs, (tuple, list)) or any(
        not isinstance(organ, dict) for organ in organs
    ):
        organs = ()
    ids = [organ.get("id") for organ in organs]
    if (
        any(not isinstance(item, str) for item in ids)
        or len(ids) != len(expected_ids)
        or set(ids) != expected_ids
    ):
        issues.append("canonical_organ_evidence_incomplete")

    escaped = [
        organ.get("name", "Unknown")
        for organ in organs
        if organ.get("human_authority_final") is not True
    ]
    if escaped:
        issues.append("organ_authority_boundary_failed")

    return {
        "kind": "organism_coherence_review",
        "coherent": not issues,
        "issues": tuple(issues[:20]),
        "body_organs_checked": len(organs),
        "review_only": True,
        "consequential_action": False,
    }


def recovery_review(review: dict[str, Any] | None = None) -> dict[str, Any]:
    """Define safe organism recovery actions without applying destructive changes."""
    coherence = coherence_review() if review is None else review
    return {
        "kind": "organism_recovery_review",
        "recovery_attention": bool(coherence.get("issues")),
        "safe_actions": (
            "reobserve_organ_state",
            "recheck_cross_organ_coherence",
            "retry_nonconsequential_analysis",
            "recover_stale_runtime_lease",
        ),
        "destructive_recovery_allowed": False,
        "authority_change_allowed": False,
        "consequential_action": False,
    }


def growth_proposal(review: dict[str, Any] | None = None) -> dict[str, Any]:
    """Turn observed drift into governed organism-growth proposals."""
    coherence = review or coherence_review()
    issues = tuple(str(issue) for issue in coherence.get("issues", ()))[:20]
    proposed = tuple(f"review:{issue}" for issue in issues)
    if not proposed:
        proposed = ("maintain_current_organism_configuration",)
    return {
        "kind": "organism_growth_proposal",
        "evidence": issues,
        "proposed_actions": proposed,
        "requires_human_approval": True,
        "sandbox_required": True,
        "reversibility_required": True,
        "independent_apply": False,
        "consequential_action": False,
    }


def physiology_evidence(
    observation: dict[str, Any], growth: dict[str, Any],
) -> dict[str, Any]:
    """Project canonical physiology coverage, not independent organ certification.

    Only checks actually performed by the bounded cycle can be attributed.
    All other systems retain Unknown until their own operational proof exists.
    """
    observed = {
        "dna": ("architecture_validation", observation.get("architecture_ready")),
        "cells": ("durable_maintenance_receipt", observation.get("runtime_job_receipt_verified")),
        "growth": ("bounded_proposal_created", bool(growth.get("proposed_actions"))),
    }
    systems = {}
    for system in PHYSIOLOGY_SYSTEMS:
        system_id = system["id"]
        check, result = observed.get(system_id, ("organ_specific_proof_missing", None))
        systems[system_id] = {
            "check": check,
            "check_observed": result is True,
            "operational_status": "Unknown",
        }
    return {
        "systems": systems,
        "full_organism_verified": False,
        "scope": "bounded_health_observation",
        "independent_execution": False,
    }


def native_anatomy_evidence(
    cycle: dict[str, Any], smi_cycle: dict[str, Any],
) -> dict[str, Any]:
    """Bind existing health observations to canonical internal and external anatomy.

    A health check is not an independent organ-level execution test. Keep all
    operational states unknown, including for organs with observed prerequisites.
    Do not infer individual brain-region or product execution from aggregate checks.
    """
    checks = smi_cycle.get("health_checks")
    if not isinstance(checks, dict):
        checks = {}
    observation = cycle.get("observation", {})
    physiology = {
        system_id: dict(evidence)
        for system_id, evidence in cycle.get("physiology_evidence", {}).get("systems", {}).items()
    }
    physiology_checks = {
        "genes": ("agent_registry",),
        "circulation": ("nexus", "thalamus_input"),
        "skin": ("identity", "permission"),
        "immune": ("aegis", "guardian"),
    }
    for system_id, names in physiology_checks.items():
        if system_id in physiology:
            physiology[system_id] = {
                "check": "+".join(names),
                "check_observed": all(checks.get(name) is True for name in names),
                "operational_status": "Unknown",
            }
    systems_checks = {
        "nexus": ("nexus",),
        "identity": ("identity", "permission"),
        "smi": ("biological_brain", "thalamus_input"),
        "aegis": ("aegis",),
        "guardian": ("guardian",),
        "war_room": ("war_room",),
        "human_authority": ("human_authority",),
        "memory": ("hrm", "conversation_memory"),
    }
    # Compact evidence: each existing ID occurs exactly once in its own registry.
    # Unmapped IDs have no attributed check and cannot inherit aggregate success.
    systems = {
        item["id"]: {
            "checks": systems_checks.get(item["id"], ()),
            "observed": bool(systems_checks.get(item["id"]))
            and all(checks.get(name) is True for name in systems_checks[item["id"]]),
        }
        for item in ORGANISM_SYSTEMS
    }
    systems["oap_core"] = {
        "checks": ("oap_core_configured",),
        "observed": observation.get("oap_core_autonomy_ready") is True,
    }
    observed_count = sum(item["observed"] is True for item in systems.values())
    mapped_count = sum(bool(item["checks"]) for item in systems.values())
    return {
        "systems": systems,
        "physiology_systems": physiology,
        "observation_coverage": {
            "canonical_systems": len(systems),
            "mapped_systems": mapped_count,
            "observed_systems": observed_count,
            "independently_verified_systems": 0,
        },
        "brain_regions": [item["id"] for item in SMI_REGIONS],
        "body_organs": [item["id"] for item in BODY_ORGANS],
        "unverified_operational_status": "Unknown",
        "full_organism_verified": False,
        "scope": "bounded_health_observation_only",
    }


def run_cycle() -> dict[str, Any]:
    """Run one full Digital Organism thought/review cycle."""
    observation = observe()
    coherence = coherence_review(observation)
    recovery = recovery_review(coherence)
    growth = growth_proposal(coherence)
    return {
        "kind": "digital_organism_autonomy_cycle",
        "mode": AUTONOMY_MODE,
        "observation": observation,
        "coherence": coherence,
        "recovery": recovery,
        "growth": growth,
        "physiology_evidence": physiology_evidence(observation, growth),
        "human_authority_final": True,
        "independent_approval": False,
        "independent_execution": False,
        "independent_apply": False,
        "consequential_action": False,
    }
