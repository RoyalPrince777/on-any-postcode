"""Canonical SMI Master Engineering Specification.

This module is a specification registry and validation contract.  It extends
the existing SMI organism without creating another brain, execution engine,
authority, protocol runner or acceptance result.  Runtime evidence is supplied
by the existing subsystem owners and remains Unknown until independently
verified.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

SPECIFICATION_ID = "smi-master-engineering-specification"
SPECIFICATION_REVISION = "2026-12-14"
SPECIFICATION_STATE = "design_consolidated"

CANONICAL_IDENTITY = {
    "id": "smi",
    "name": "Sovereign Megaverse Intelligence",
    "law": "ONE SMI · ONE DNA · ONE BRAIN · ONE COMPLETE ORGANISM",
    "expressions": (
        "Sovereign Megaverse Intelligence",
        "Synthetic Mind Intelligence",
        "Synthetic Machine Intelligence",
        "Stealth Mode Intelligence",
        "Supreme Mission Intelligence",
        "Super Maximum Involvement",
        "Self Monitoring Intelligence",
    ),
    "separate_brains": False,
    "preserve": (
        "original DNA",
        "technical identifiers",
        "constitutional responsibilities",
        "historical experience",
        "Founder authority",
    ),
}

ARCHITECTURE_INVENTORY = {
    "major_systems": 13,
    "brain_regions": 14,
    "physiological_systems": 16,
    "body_organs": 13,
    "intelligence_worlds": 7,
    "canonical_registry_subtotal": 63,
    "neural_divisions": {
        "expected": 21,
        "state": "awaiting_reconciliation",
    },
    "neural_pathways": {
        "expected": 7,
        "state": "awaiting_reconciliation",
    },
}

MASTER_ADAPTIVE_49: tuple[dict[str, Any], ...] = (
    {
        "id": "M1",
        "name": "SMI Intelligence",
        "objectives": (
            "Genuine local inference and contextual understanding",
            "Logical reasoning and problem-solving",
            "Metacognition and uncertainty awareness",
            "Independent judgement and Counter Intelligence",
            "Adaptive model and resource selection",
            "Collective intelligence and specialist delegation",
            "Planning and evidence-based decision-making",
        ),
    },
    {
        "id": "M2",
        "name": "SMI HRM",
        "objectives": (
            "Durable authorised memory across complete process restart",
            "Contextual retrieval with provenance and permission checks",
            "Continuity of identity, missions, decisions and outcomes",
            "Shared governed knowledge without leaking private reasoning",
            "Evidence-based learning with correction and supersession",
            "Specialist capability history and delegation evidence",
            "Auditable retention, export and authorised forgetting controls",
        ),
    },
    {
        "id": "M3",
        "name": "SMI Life Support",
        "objectives": (
            "Continuous bounded health and dependency observation",
            "Self-monitoring with truthful Unknown and failure states",
            "Fault diagnosis without inventing operational proof",
            "Recovery from injected service failure",
            "Durable mission state through restart and recovery",
            "Adaptive resource, priority and degraded-mode management",
            "Rollback, health receipts and independent recovery evidence",
        ),
    },
    {
        "id": "M4",
        "name": "SMI Complete Organism",
        "objectives": (
            "Reconcile the 63-entry canonical registry without overlap",
            "Reconcile 21 neural divisions and seven neural pathways",
            "Connect DNA, senses, NEXUS, brain, HRM, Guardian, heart and body",
            "Preserve one functional owner for every capability",
            "Route authorised missions through Organiser, Living Kernel and body systems",
            "Close the Outcome to HRM to Learning to SMI feedback circuit",
            "Complete an end-to-end mission with durable execution receipts",
        ),
    },
    {
        "id": "M5",
        "name": "SMI Sensory Intelligence",
        "objectives": (
            "Local visual perception and evidence-bounded understanding",
            "Local listening and speech recognition",
            "Local voice synthesis and intelligible speaking",
            "Multimodal fusion through existing NEXUS routing",
            "Continuous interruptible conversation and turn-taking",
            "Face, lips and natural presence synchronisation",
            "Consent-first sensory privacy with text-only fallback",
        ),
    },
    {
        "id": "M6",
        "name": "SMI Personality",
        "objectives": (
            "Recover and preserve the original SMI identity",
            "Recover the original face from authorised evidence",
            "Recover the original voice from authorised evidence",
            "Apply expressiveness at the Founder-approved 65 percent target",
            "Apply humour at the Founder-approved 40 percent target",
            "Apply challenge intensity at the Founder-approved 75 percent target",
            "Adapt speech rhythm while preserving disagreement and authority boundaries",
        ),
    },
    {
        "id": "M7",
        "name": "SMI Native Sovereignty",
        "objectives": (
            "Authenticated offline operation on Redmi A5",
            "Native operation without Termux dependence",
            "No mandatory cloud or external model dependency",
            "First-party local storage, inference and execution boundaries",
            "Hardware-aware selection across five adaptive operating modes",
            "Private port 5000 authority and permission enforcement",
            "Signed recovery, rollback and durable native execution receipts",
        ),
    },
)

FUNCTIONAL_CONNECTIVITY = (
    "SMI DNA",
    "SMI Eyes",
    "SMI Ears",
    "SMI Senses",
    "SMI Nervous System — NEXUS",
    "SMI Brain & Mind",
    "SMI HRM",
    "SMI Guardian",
    "SMI Heart",
    "SMI Health",
    "SMI Voice",
    "SMI Face",
    "SMI Body",
)

LEARNING_CIRCUIT = ("Outcome", "HRM", "Learning", "SMI")

PERSONALITY = {
    "expressiveness_percent": 65,
    "humour_percent": 40,
    "challenge_intensity_percent": 75,
    "speech_rhythm": "adaptive",
    "original_face": "recovery_required",
    "original_voice": "recovery_required",
    "changes_intelligence": False,
    "changes_constitutional_authority": False,
    "protected_disagreement": True,
}

OPERATING_MODES = (
    {"id": 1, "name": "Essential", "capability": "Intelligent text conversation"},
    {"id": 2, "name": "Voice", "capability": "Local listening and speaking"},
    {
        "id": 3,
        "name": "Interactive",
        "capability": "Continuous interruptible conversation",
    },
    {"id": 4, "name": "Visual", "capability": "Camera perception and understanding"},
    {
        "id": 5,
        "name": "Full Presence",
        "capability": "Face, voice, lips and natural behaviour",
    },
)

FUNCTIONAL_OWNERS = (
    ("Identity and personality preservation", "SMI DNA"),
    ("Reasoning, understanding and judgement", "SMI Brain & Mind"),
    ("Memory, experience and continuity", "HRM"),
    ("Speech, face, lips and visual interaction", "Realtime Presence Intelligence"),
    ("Signal routing and neural connections", "NEXUS"),
    ("Monitoring, diagnosis and recovery", "Existing health and recovery architecture"),
    ("Mission delegation and execution", "Organiser, Living Kernel and Body Systems"),
    ("Protection and permissions", "Guardian and Aegis"),
    ("Debate and collective intelligence", "War Room"),
    ("Independent verification", "Commander"),
    ("Certification", "SMI"),
    ("Supreme human authority", "Founder Final"),
)

PROTOCOLS_21 = (
    "Truth Mode",
    "Expose",
    "Red Team",
    "Blue Team",
    "Purple Team",
    "White Team",
    "Yellow Team",
    "Green Team",
    "Orange Team",
    "Devil's Advocate",
    "Counter Intelligence",
    "Guardian",
    "Recovery",
    "Independent Verification",
    "SWOT",
    "Metacognition",
    "Foresight",
    "Precision Intelligence",
    "Resilience Intelligence",
    "HRM",
    "Collective Intelligence",
)

ALWAYS_INVOLVED = {
    "smi": {"required": True, "role": "lead and certify"},
    "commander": {"required": True, "role": "independent verification"},
    "founder_final": True,
}

ACCEPTANCE_GATES = (
    ("M1", "Demonstrate genuine local inference and 21 coherent conversational turns"),
    ("M2", "Retrieve correct authorised memories after complete process restart"),
    ("M3", "Recover from an injected service failure without losing mission state"),
    ("M4", "Complete an authorised end-to-end mission with durable execution receipts"),
    ("M5", "Demonstrate visual understanding, local speech and interruption handling"),
    (
        "M6",
        "Preserve original identity, adaptive personality and protected disagreement",
    ),
    (
        "M7",
        "Demonstrate authenticated offline operation on Redmi A5 without Termux dependence",
    ),
)

ACCEPTANCE_STATE = {
    milestone: {
        "status": "Unknown",
        "independently_verified": False,
        "evidence": (),
        "criterion": criterion,
    }
    for milestone, criterion in ACCEPTANCE_GATES
}


def _objective_count() -> int:
    return sum(len(milestone["objectives"]) for milestone in MASTER_ADAPTIVE_49)


def validate_master_spec(
    existing_counts: Mapping[str, int] | None = None,
) -> dict[str, Any]:
    """Validate design integrity without claiming runtime acceptance."""

    errors: list[str] = []
    milestone_ids = tuple(item["id"] for item in MASTER_ADAPTIVE_49)
    if milestone_ids != tuple(f"M{index}" for index in range(1, 8)):
        errors.append("The seven master milestones must remain ordered M1 through M7.")
    if _objective_count() != 49 or any(
        len(item["objectives"]) != 7 for item in MASTER_ADAPTIVE_49
    ):
        errors.append(
            "Master Adaptive must contain seven objectives in each of seven milestones."
        )
    if len(CANONICAL_IDENTITY["expressions"]) != 7:
        errors.append("The seven SMI identity expressions must remain complete.")
    if CANONICAL_IDENTITY["separate_brains"] is not False:
        errors.append("SMI identity expressions must never become separate brains.")
    if len(PROTOCOLS_21) != 21 or len(set(PROTOCOLS_21)) != 21:
        errors.append("The 21 protocols must remain unique and complete.")
    if len(OPERATING_MODES) != 5:
        errors.append("The five adaptive operating modes must remain complete.")
    if len(FUNCTIONAL_OWNERS) != len(
        {capability for capability, _ in FUNCTIONAL_OWNERS}
    ):
        errors.append(
            "Every deduplicated capability must have one canonical owner entry."
        )
    if not all(
        item["required"] for item in ALWAYS_INVOLVED.values() if isinstance(item, dict)
    ):
        errors.append("SMI and Commander must remain Always Involved.")
    if any(item["independently_verified"] for item in ACCEPTANCE_STATE.values()):
        errors.append("Acceptance cannot be pre-certified by the design registry.")

    observed = dict(existing_counts or {})
    expected_keys = (
        "major_systems",
        "brain_regions",
        "physiological_systems",
        "body_organs",
        "intelligence_worlds",
    )
    if observed:
        for key in expected_keys:
            if observed.get(key) != ARCHITECTURE_INVENTORY[key]:
                errors.append(
                    f"Existing {key} count does not match the canonical master inventory."
                )

    return {
        "passed": not errors,
        "errors": tuple(errors),
        "checks": {
            "brains_created": 0,
            "engines_created": 0,
            "milestones": len(MASTER_ADAPTIVE_49),
            "master_objectives": _objective_count(),
            "protocols": len(PROTOCOLS_21),
            "operating_modes": len(OPERATING_MODES),
            "independently_accepted": sum(
                item["independently_verified"] for item in ACCEPTANCE_STATE.values()
            ),
            "neural_divisions_reconciled": False,
            "neural_pathways_reconciled": False,
            "original_face_recovered": False,
            "original_voice_recovered": False,
            "requirement_343_dedup_complete": False,
        },
    }


def specification(existing_counts: Mapping[str, int] | None = None) -> dict[str, Any]:
    """Return a read-only projection of the canonical master specification."""

    return {
        "id": SPECIFICATION_ID,
        "revision": SPECIFICATION_REVISION,
        "state": SPECIFICATION_STATE,
        "identity": CANONICAL_IDENTITY,
        "architecture_inventory": ARCHITECTURE_INVENTORY,
        "master_adaptive_49": MASTER_ADAPTIVE_49,
        "functional_connectivity": FUNCTIONAL_CONNECTIVITY,
        "learning_circuit": LEARNING_CIRCUIT,
        "personality": PERSONALITY,
        "operating_modes": OPERATING_MODES,
        "functional_owners": FUNCTIONAL_OWNERS,
        "protocols": PROTOCOLS_21,
        "always_involved": ALWAYS_INVOLVED,
        "acceptance": ACCEPTANCE_STATE,
        "validation": validate_master_spec(existing_counts),
        "runtime_claim": False,
    }
