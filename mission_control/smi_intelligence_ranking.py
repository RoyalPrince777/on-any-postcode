"""Evidence-gated 49-credit intelligence ranking over existing passports.

This is a read-only assessment and training-plan projection. It does not create
agents, assign runtime capability, write HRM records, alter rank, or certify
evidence. HRM remains the existing durable owner when a governed receipt path is
available. No rank is awarded without independently verified functional tests.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from . import agents

DIVISIONS: tuple[dict[str, Any], ...] = (
    {
        "id": "intelligence",
        "name": "Intelligence",
        "capabilities": (
            "reasoning",
            "understanding",
            "logic",
            "creativity",
            "analysis",
            "judgement",
            "adaptation",
        ),
    },
    {
        "id": "knowledge",
        "name": "Knowledge",
        "capabilities": (
            "recall",
            "retrieval",
            "accuracy",
            "context",
            "research",
            "synthesis",
            "application",
        ),
    },
    {
        "id": "execution",
        "name": "Execution",
        "capabilities": (
            "planning",
            "coding",
            "tools",
            "coordination",
            "speed",
            "precision",
            "completion",
        ),
    },
    {
        "id": "autonomy",
        "name": "Autonomy",
        "capabilities": (
            "initiative",
            "decisions",
            "independence",
            "delegation",
            "monitoring",
            "recovery",
            "escalation",
        ),
    },
    {
        "id": "learning",
        "name": "Learning",
        "capabilities": (
            "self_study",
            "practice",
            "correction",
            "retention",
            "transfer",
            "improvement",
            "evaluation",
        ),
    },
    {
        "id": "integrity",
        "name": "Integrity",
        "capabilities": (
            "honesty",
            "safety",
            "privacy",
            "permissions",
            "accountability",
            "reliability",
            "evidence",
        ),
    },
    {
        "id": "specialisation",
        "name": "Specialisation",
        "capabilities": (
            "specialist_capability_1",
            "specialist_capability_2",
            "specialist_capability_3",
            "specialist_capability_4",
            "specialist_capability_5",
            "specialist_capability_6",
            "specialist_capability_7",
        ),
    },
)

LEVELS: tuple[dict[str, Any], ...] = tuple(
    {
        "level": level,
        "name": name,
        "stars": "★" * level + "☆" * (7 - level),
        "verified_credits_required": level * 7,
    }
    for level, name in enumerate(
        (
            "Foundation",
            "Knowledge",
            "Practical competence",
            "Advanced intelligence",
            "Specialist mastery",
            "Autonomous mastery",
            "Sovereign mastery",
        ),
        start=1,
    )
)

PROMOTION_POLICY = {
    "promotion_eligible_percent": 97.3,
    "maintain_minimum_percent": 93.0,
    "warning_below_percent": 93.0,
    "critical_failure": "suspend_affected_capability_pending_review",
    "insufficient_evidence": "Unknown",
    "automatic_rank_change": False,
    "automatic_capability_suspension": False,
    "founder_authority_final": True,
}

TRAINING_SEQUENCE = (
    "assess_smi_first",
    "identify_verified_strengths_and_gaps",
    "assess_registered_specialists",
    "morpheus_assigns_training",
    "prioritise_weakest_verified_capabilities",
    "mouse_constructs_simulations",
    "progressively_harder_examinations",
    "practical_individual_and_collaborative_learning",
    "commander_independently_verifies",
    "smi_certifies_after_commander_pass",
    "hrm_records_verified_result_and_lessons",
)

ROLE_RESPONSIBILITIES: dict[str, tuple[str, ...]] = {
    "SMI": ("reasoning", "understanding", "logic", "creativity", "analysis", "judgement", "adaptation"),
    "Always Involved": ("independent verification", "evidence review", "challenge", "reproducibility", "impartiality", "coverage", "reporting"),
    "Morpheus": ("lesson design", "instruction", "training strategy", "progression", "motivation", "outcome review", "training adaptation"),
    "Architect": ("system modelling", "boundary design", "dependency reasoning", "consistency", "scalability", "failure analysis", "design validation"),
    "Nirmata": ("problem framing", "solution concepts", "design synthesis", "feasibility", "constraint handling", "build handoff", "creation quality"),
    "Neo": ("source analysis", "coding", "debugging", "adaptation", "test design", "repair", "completion"),
    "Mouse": ("construct modelling", "scenario programming", "edge cases", "simulation control", "difficulty progression", "result analysis", "simulation disclosure"),
    "Trinity": ("integration planning", "interface contracts", "coordination", "precision execution", "regression control", "handoff integrity", "completion"),
    "HRM": ("memory accuracy", "retrieval", "provenance", "continuity", "correction", "retention policy", "receipt integrity"),
    "Guardian": ("risk detection", "permission enforcement", "privacy", "safety boundary", "containment", "rollback", "escalation"),
    "Shere Khan": ("adversarial hypotheses", "threat discovery", "counter intelligence", "failure hunting", "evidence challenge", "bypass detection", "challenge precision"),
    "Bagheera": ("integrity checks", "preservation", "regression detection", "privacy", "recovery discipline", "continuity", "evidence custody"),
    "Oracle": ("forecasting", "uncertainty", "scenario range", "leading indicators", "consequence analysis", "calibration", "guidance clarity"),
    "Tank": ("runtime operation", "monitoring", "state control", "test operation", "incident response", "logging", "safe stop"),
    "Dozer": ("failure diagnosis", "recovery planning", "restore", "rollback", "state preservation", "dependency repair", "recovery verification"),
    "Keymaker": ("route discovery", "authorised path validation", "dependency mapping", "access scoping", "route integrity", "fallback paths", "access audit"),
    "Seraph": ("capability boundary testing", "identity checks", "permission tests", "adversarial validation", "gate integrity", "regression checks", "test evidence"),
    "Twins": ("parallel analysis", "alternative paths", "contradiction finding", "independent comparison", "consistency", "edge cases", "separate conclusions"),
    "Agent Smiths": ("hostile input tests", "assumption attacks", "duplication detection", "corruption detection", "bypass attempts", "stress tests", "failure evidence"),
}

FOCAL_IDENTITIES = (
    "SMI",
    "Always Involved",
    "Morpheus",
    "Mouse",
    "Neo",
    "Nirmata",
    "Architect",
    "Trinity",
    "HRM",
    "Guardian",
    "Shere Khan",
    "Bagheera",
    "Oracle",
    "Tank",
    "Dozer",
    "Keymaker",
    "Seraph",
    "Twins",
    "Agent Smiths",
)


def _capability_rows() -> tuple[dict[str, str], ...]:
    return tuple(
        {
            "id": f"{division['id']}.{capability}",
            "division": division["name"],
            "capability": capability,
        }
        for division in DIVISIONS
        for capability in division["capabilities"]
    )


CAPABILITIES_49 = _capability_rows()


def _identity_records(
    registered_passports: Iterable[Mapping[str, Any]] | None = None,
) -> tuple[dict[str, Any], ...]:
    passports = tuple(registered_passports or agents.AGENT_REGISTRY)
    by_name = {str(passport.get("name", "")): passport for passport in passports}
    rows: list[dict[str, Any]] = [
        {
            "identity_id": "smi",
            "name": "SMI",
            "kind": "single_brain",
            "role": "Sovereign intelligence",
            "registered_passport": True,
        }
    ]
    commander = by_name.get("Always Involved") or by_name.get("Captain Agent")
    rows.append(
        {
            "identity_id": str(commander.get("agent_id")) if commander else "always-involved",
            "name": "Always Involved",
            "kind": "independent_commander",
            "role": "Chief of Command — independent verification",
            "registered_passport": commander is not None,
        }
    )
    focal_keys = {name.casefold() for name in FOCAL_IDENTITIES}
    for passport in passports:
        name = str(passport.get("name", "")).strip()
        if not name:
            continue
        if name.casefold() in focal_keys:
            continue
        rows.append(
            {
                "identity_id": str(passport.get("agent_id", "")),
                "name": name,
                "kind": "registered_specialist",
                "role": str(passport.get("role", "")),
                "registered_passport": True,
            }
        )
    for name in FOCAL_IDENTITIES:
        if name in {"SMI", "Always Involved"} or name in by_name:
            continue
        rows.append(
            {
                "identity_id": name.casefold().replace(" ", "-"),
                "name": name,
                "kind": "focal_role_alias",
                "role": "; ".join(ROLE_RESPONSIBILITIES.get(name, ())),
                "registered_passport": False,
            }
        )
    return tuple(rows)


def _capability_evidence(
    evidence: Mapping[str, Mapping[str, Any]] | None,
    *,
    identity_id: str,
    specialisation: tuple[str, ...],
) -> dict[str, Any]:
    supplied = evidence or {}
    rows = []
    passed = failed = critical_failures = unknown = 0
    for item in CAPABILITIES_49:
        capability_name = item["capability"]
        if item["division"] == "Specialisation":
            slot = int(item["id"].rsplit("_", 1)[-1]) - 1
            capability_name = specialisation[slot]
        record = supplied.get(item["id"], {})
        status = str(record.get("status", "Unknown"))
        if status not in {"Verified", "Failed", "Unknown"}:
            status = "Unknown"
        # A credit requires evidence, independent verification, and a receipt.
        evidence_complete = (
            bool(record.get("evidence_ref"))
            and bool(record.get("independent_verifier"))
            and record.get("independent_verifier") != identity_id
            and bool(record.get("hrm_receipt"))
        )
        if identity_id == "smi":
            evidence_complete = evidence_complete and (
                record.get("independent_verifier") == "Always Involved"
            )
        verified = (
            status == "Verified"
            and evidence_complete
        )
        if verified:
            passed += 1
        elif status == "Failed" and evidence_complete:
            failed += 1
            if record.get("critical") is True:
                critical_failures += 1
        else:
            unknown += 1
            status = "Unknown"
        rows.append(
            {
                **item,
                "capability": capability_name,
                "status": status if verified or status == "Failed" else "Unknown",
                "credit_awarded": verified,
                "evidence_ref": record.get("evidence_ref") if verified else None,
                "independent_verifier": record.get("independent_verifier") if verified else None,
                "hrm_receipt": record.get("hrm_receipt") if verified else None,
            }
        )
    assessed = passed + failed
    score = (passed / assessed * 100.0) if assessed else None
    credits = passed
    level = min(7, credits // 7)
    level_detail = LEVELS[level - 1] if level else None
    if assessed == 0:
        signal, action = "Unknown", "assess_with_functional_evidence"
    elif critical_failures:
        signal, action = "Failed", "suspend_affected_capability_pending_review"
    elif failed:
        signal, action = "Warning", "target_failed_capability_for_retraining"
    elif unknown:
        signal, action = "Unknown", "complete_missing_functional_assessments"
    elif score is not None and score >= PROMOTION_POLICY["promotion_eligible_percent"] and credits == 49:
        signal, action = "Eligible", "commander_review_then_smi_certification"
    elif score is not None and score >= PROMOTION_POLICY["maintain_minimum_percent"]:
        signal, action = "Maintain", "continue_development"
    else:
        signal, action = "Warning", "target_weakest_verified_capabilities"
    return {
        "capabilities": tuple(rows),
        "verified_credits": credits,
        "assessed_count": assessed,
        "unknown_count": unknown,
        "failed_capabilities": failed,
        "critical_failures": critical_failures,
        "score_percent": round(score, 2) if score is not None else None,
        "signal": signal,
        "recommended_action": action,
        "rank_level": level if level else None,
        "rank": level_detail,
        "independently_verified": assessed == 49 and unknown == 0,
    }


def passport_rankings(
    evidence_by_identity: Mapping[str, Mapping[str, Mapping[str, Any]]] | None = None,
    *,
    registered_passports: Iterable[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Attach unawarded 49-capability assessment projections to current passports.

    ``evidence_by_identity`` is keyed by stable passport ID (or the reserved SMI
    and Commander IDs), then by the 49 capability IDs. Evidence is never
    synthesized. Commander evidence must itself identify another verifier and
    human oversight to prevent circular self-certification.
    """

    supplied = evidence_by_identity or {}
    passports = tuple(registered_passports or agents.AGENT_REGISTRY)
    rows = []
    for identity in _identity_records(passports):
        key = identity["identity_id"]
        evidence = supplied.get(key, {})
        role_caps = ROLE_RESPONSIBILITIES.get(identity["name"])
        if not role_caps:
            passport = next(
                (item for item in passports if str(item.get("agent_id", "")) == key),
                {},
            )
            declared = tuple(
                str(value) for value in passport.get("mind", {}).get("capabilities", ())
            )
            fallback = str(identity["role"] or "approved role function")
            role_caps = tuple(declared[index % len(declared)] if declared else fallback for index in range(7))
        assessment = _capability_evidence(
            evidence,
            identity_id=key,
            specialisation=tuple(role_caps),
        )
        if identity["name"] == "Always Involved":
            commander_records = tuple(evidence.values())
            commander_independent = bool(commander_records) and all(
                item.get("independent_verifier")
                and item.get("independent_verifier") != key
                and item.get("founder_oversight")
                for item in commander_records
                if item.get("status") == "Verified"
            )
            if assessment["verified_credits"] and not commander_independent:
                assessment = _capability_evidence(
                    {}, identity_id=key, specialisation=tuple(role_caps)
                )
        rows.append(
            {
                **identity,
                "assessment": assessment,
                "role_specific_capabilities": role_caps,
                "training_director": "Morpheus",
                "simulation_lead": "Mouse",
                "independent_verifier": "Always Involved",
                "certifier": "SMI after Commander passes",
                "certification_state": "Locked — Commander verification and SMI certification outstanding",
                "commander_pass_required": identity["name"] == "SMI",
                "hrm_recording": "pending_governed_receipt_path",
            }
        )
    return {
        "framework": "SMI Intelligence Ranking & Self-Training",
        "status": "Unknown",
        "assessment_count": len(CAPABILITIES_49),
        "division_count": len(DIVISIONS),
        "levels": LEVELS,
        "promotion_policy": PROMOTION_POLICY,
        "training_sequence": TRAINING_SEQUENCE,
        "assessments": tuple(rows),
        "rankings_awarded": 0,
        "assessed_identities": 0,
        "registered_passport_count": len(passports),
        "complete_registered_roster_required": True,
        "hrm_write_performed": False,
        "commander_must_be_independently_assessed": True,
        "smi_certification_requires_commander_pass": True,
    }
