"""Live, governed recursive-improvement projection for Personal SMI.

The loop reads current production evidence, compares the SMI, OAP CORE and
whole-organism views, and prepares a deterministic reversible candidate when
weaknesses are present.  It never writes memory, calls a provider, approves a
candidate or applies a change.  Promotion remains on the signed level-zero
Human Authority + Living Kernel path.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import (
    agents,
    hrm_agent_lifecycle,
    oap_core_autonomy,
    organism_autonomy,
    organism_runtime,
    smi_completion_contract,
    smi_runtime_autonomy,
)

MODE = "GOVERNED_RECURSIVE_REVIEW"
LOOP_STAGES = (
    "SENSE",
    "THINK",
    "REMEMBER",
    "RECOMMEND",
    "APPROVE",
    "ACT",
    "LOG",
)
HARD_LOCKS = (
    "self_approval",
    "self_apply_improvement",
    "self_deploy",
    "permission_change",
    "constitution_change",
    "unregistered_agent_creation",
    "production_migration",
    "secret_export",
    "payment_or_value_transfer",
    "real_world_dispatch",
)


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _safe_cycle(
    reader: Callable[[], Mapping[str, Any]], *, error_code: str
) -> dict[str, Any]:
    """Read one evidence layer and turn any failure into explicit unknown state."""

    try:
        result = reader()
    except Exception:  # noqa: BLE001 - improvement truth must fail closed.
        return {
            "available": False,
            "error": error_code,
            "consequential_action": False,
        }
    if not isinstance(result, Mapping):
        return {
            "available": False,
            "error": error_code,
            "consequential_action": False,
        }
    return {"available": True, **dict(result)}


def _values(value: object) -> tuple[str, ...]:
    if isinstance(value, str):
        return (value,) if value.strip() else ()
    if not isinstance(value, Iterable) or isinstance(value, (bytes, Mapping)):
        return ()
    return tuple(str(item).strip() for item in value if str(item).strip())


def _collect_weaknesses(
    smi: Mapping[str, Any],
    core: Mapping[str, Any],
    organism: Mapping[str, Any],
    completion: Mapping[str, Any],
) -> tuple[str, ...]:
    weaknesses: list[str] = []

    for label, snapshot in (
        ("smi", smi),
        ("oap_core", core),
        ("organism", organism),
        ("completion", completion),
    ):
        if snapshot.get("available") is not True:
            weaknesses.append(f"unknown:{label}_evidence")

    smi_proposal = smi.get("proposal")
    if isinstance(smi_proposal, Mapping):
        weaknesses.extend(_values(smi_proposal.get("evidence")))

    core_coherence = core.get("coherence")
    if isinstance(core_coherence, Mapping):
        weaknesses.extend(_values(core_coherence.get("issues")))

    organism_coherence = organism.get("coherence")
    if isinstance(organism_coherence, Mapping):
        weaknesses.extend(_values(organism_coherence.get("issues")))

    for gate in completion.get("missing_proof_gates", ()) or ():
        if isinstance(gate, Mapping):
            gate_id = str(gate.get("id") or "").strip()
            if gate_id:
                weaknesses.append(f"proof_required:{gate_id}")

    # Preserve the strongest first-seen signal, deduplicate, and bound scope.
    return tuple(dict.fromkeys(weaknesses))[:21]


def agent_review_inventory() -> dict[str, Any]:
    """Expose canonical agent review targets, not invented performance evidence."""
    try:
        registry = tuple(agents.AGENT_REGISTRY)
        validation = agents.validate_agent_registry(agents=registry)
        if validation.get("registry_complete") is not True:
            raise ValueError("registry validation failed")
        rows = []
        for agent in registry:
            mind = agent.get("mind")
            capabilities = _values(mind.get("capabilities")) if isinstance(mind, Mapping) else ()
            role = str(agent.get("role") or "").strip()
            rows.append({
                "agent_id": agent["agent_id"],
                "name": agent["name"],
                "role": role,
                "capabilities": capabilities,
                "source_review_targets": tuple(
                    target for target, missing in (
                        ("role_missing", not role),
                        ("capabilities_missing", not capabilities),
                    ) if missing
                ),
                "runtime_evidence_status": "UNKNOWN",
                "upgrade_status": "REVIEW_REQUIRED",
                "performance_verified": False,
                "human_intelligence_review": hrm_agent_lifecycle.human_intelligence_review(),
                "prior_answer_review": {
                    "status": "AWAITING_PRIVATE_SOURCE_READBACK",
                    "source": "owner-scoped Organiser conversation archive",
                    "required": ("attributed_original_answer", "canonical_passport_binding",
                                 "source_reference", "reflection", "evidence_backed_next_action"),
                    "creative_dialogue_is_performance_proof": False,
                    "native_answer_delivery_verified": False,
                },
            })
        if len({row["agent_id"] for row in rows}) != len(rows):
            raise ValueError("duplicate passport")
    except Exception:  # noqa: BLE001 - never claim review coverage on registry failure.
        return {
            "available": False, "error": "canonical_registry_unavailable_or_invalid",
            "agent_count": None, "agents": [], "runtime_verified": False,
            "upgrades_applied": False, "consequential_action": False,
        }
    return {
        "available": True,
        "agent_count": len(rows),
        "human_intelligence_criteria": hrm_agent_lifecycle.human_intelligence_review(),
        "human_intelligence_source": "Impossible Series learning themes; not runtime proof",
        "agents": rows,
        "runtime_verified": False,
        "conversation_receipts_verified": False,
        "archive_verified": False,
        "upgrades_applied": False,
        "consequential_action": False,
    }


def mandatory_recovery_review() -> dict[str, Any]:
    """Run bounded source red-team checks; never certify runtime or apply changes."""
    root = Path(__file__).resolve().parents[1]
    paths = {
        "dashboard": "mission_control/templates/smi_command_dashboard.html",
        "directory": "templates/_oap_world_navigation.html",
        "home": "templates/home.html",
        "world": "templates/world.html",
        "boundary": "mission_control/surface_security.py",
        "views": "mission_control/views.py",
    }
    sources = {}
    for name, relative in paths.items():
        try:
            sources[name] = (root / relative).read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            sources[name] = None

    def row(key: str, title: str, finding: str, *names: str) -> dict[str, Any]:
        return {
            "id": key, "priority": title, "finding": finding,
            "source_paths": tuple(paths[name] for name in names),
            "runtime_status": "UNKNOWN", "repair_verified": False,
        }

    dash = sources["dashboard"]
    home = sources["home"]
    world = sources["world"]
    boundary = sources["boundary"]
    views = sources["views"]
    include = '{% include "_oap_world_navigation.html" %}'
    privacy = (
        "SOURCE_UNAVAILABLE" if any(value is None for value in (dash, home, world))
        else "DIRECTORY_EXPOSED_IN_PUBLIC_TEMPLATE" if include in home or include in world
        else "DIRECTORY_PRIVATE_SOURCE_ONLY" if include in dash
        else "PRIVATE_DIRECTORY_MISSING"
    )
    auth = (
        "SOURCE_UNAVAILABLE" if views is None
        else "FOUNDER_DECORATOR_PRESENT" if '@web_security.login_required(founder_only=True)\ndef smi_command_dashboard_view' in views
        else "FOUNDER_DECORATOR_NOT_FOUND"
    )
    gateway = (
        "SOURCE_UNAVAILABLE" if boundary is None
        else "GATEWAY_DASHBOARD_REDIRECT_REVIEW"
        if '"/mission/smi": "/mission/ollama"' in boundary
        else "NO_LITERAL_DASHBOARD_REDIRECT_FOUND"
    )
    ui = (
        "SOURCE_UNAVAILABLE" if dash is None
        else "CHARACTER_ASSET_NOT_VERIFIED" if "full-body character asset not yet verified" in dash
        else "ORIGINAL_UI_COMPARISON_REQUIRED"
    )
    directory = sources["directory"]
    duplicates = () if directory is None else tuple(sorted(
        href for href, count in Counter(re.findall(r'href="(/[^"]+)"', directory)).items()
        if count > 1
    ))
    duplicate_finding = (
        "SOURCE_UNAVAILABLE" if directory is None
        else "DUPLICATE_DIRECTORY_DESTINATIONS" if duplicates
        else "DIRECTORY_UNIQUE_FULL_AUDIT_REQUIRED"
    )
    rows = (
        row("private_first", "Founder-private port 5000", privacy, "dashboard", "home", "world"),
        row("authentication", "Authentication and Guardian", auth, "views"),
        row("original_ui", "Original character-first UI", ui, "dashboard"),
        row("consolidation", "Dashboard and chat consolidation", gateway, "boundary"),
        {**row("duplicates", "Duplicate routes, controls and registries", duplicate_finding, "directory", "dashboard", "boundary"),
         "duplicate_directory_destinations": duplicates},
        row("native_verification", "Native SMI and Redmi A5 verification", "INDEPENDENT_TARGET_RECEIPTS_REQUIRED"),
        row("publication", "Founder Final before publication", "PUBLICATION_GATE_RUNTIME_PROOF_REQUIRED"),
    )
    return {
        "commander": "SMI Commander",
        "standing_review": True,
        "truth_over_everything": True,
        "my_world_first": True,
        "all_agents_included_in_review": True,
        "priorities": rows,
        "publication_authorized": False,
        "automatic_apply": False,
        "native_execution_verified": False,
        "independent_agent_verdicts": False,
        "human_authority_final": True,
    }


def recovery_review_targets(recovery: Mapping[str, Any]) -> tuple[dict[str, Any], ...]:
    """Translate observed faults and missing proof into distinct bounded actions."""
    observed_faults = {
        "DIRECTORY_EXPOSED_IN_PUBLIC_TEMPLATE": "Remove private navigation from public templates and test anonymous access.",
        "PRIVATE_DIRECTORY_MISSING": "Restore the existing authenticated directory.",
        "DUPLICATE_DIRECTORY_DESTINATIONS": "Consolidate repeated directory destinations while preserving every distinct function.",
        "FOUNDER_DECORATOR_NOT_FOUND": "Inspect the actual route authority boundary and test unauthorised access.",
        "GATEWAY_DASHBOARD_REDIRECT_REVIEW": "Inspect gateway alias routing; preserve authenticated dashboard and chat functions.",
    }
    targets = []
    for row in recovery.get("priorities", ()):
        finding = row["finding"]
        fault = finding in observed_faults
        targets.append({
            "id": row["id"],
            "finding": finding,
            "kind": "SOURCE_REPAIR_REVIEW" if fault else "PROOF_REQUIRED",
            "next_action": observed_faults.get(
                finding, "Obtain independent target evidence for " + row["priority"]
            ),
            "source_paths": row["source_paths"],
            "challenge": "Shere Khan",
            "preserve": "Bagheera",
            "verified": False,
        })
    # Prioritise actionable observed faults without inventing severity or scores.
    return tuple(sorted(targets, key=lambda item: item["kind"] != "SOURCE_REPAIR_REVIEW"))


def recovery_intelligence_snapshot() -> dict[str, Any]:
    """One canonical projection shared by the worker and improvement review."""
    recovery = mandatory_recovery_review()
    targets = recovery_review_targets(recovery)
    material = tuple((item["id"], item["finding"], item["kind"]) for item in targets)
    fingerprint = hashlib.sha256(
        json.dumps(material, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return {
        "agent_review": agent_review_inventory(),
        "mandatory_recovery": recovery,
        "recovery_review_targets": targets,
        "recovery_findings_digest": fingerprint,
    }


def status() -> dict[str, Any]:
    """Return the stable authority contract without running a live probe."""

    return {
        "component": "SMI Governed Recursive Improvement",
        "configured": True,
        "mode": MODE,
        "loop": LOOP_STAGES,
        "automatic_observation": True,
        "automatic_weakness_detection": True,
        "automatic_candidate_preparation": True,
        "automatic_approval": False,
        "automatic_apply": False,
        "automatic_deploy": False,
        "sandbox_required": True,
        "reversibility_required": True,
        "signed_human_approval_required": True,
        "living_kernel_required": True,
        "hard_locks": HARD_LOCKS,
        "human_authority_final": True,
        "no_fake_green": True,
    }


def run_cycle() -> dict[str, Any]:
    """Run one live evidence review and prepare, but never apply, a candidate."""

    smi = _safe_cycle(
        smi_runtime_autonomy.run_cycle,
        error_code="smi_runtime_evidence_unavailable",
    )
    core = _safe_cycle(
        oap_core_autonomy.run_cycle,
        error_code="oap_core_evidence_unavailable",
    )
    organism = _safe_cycle(
        organism_autonomy.run_cycle,
        error_code="organism_evidence_unavailable",
    )
    completion = _safe_cycle(
        smi_completion_contract.completion_status,
        error_code="completion_evidence_unavailable",
    )
    intelligence = recovery_intelligence_snapshot()
    agent_review = intelligence["agent_review"]
    recovery_targets = intelligence["recovery_review_targets"]
    weaknesses = _collect_weaknesses(smi, core, organism, completion)
    recovery_faults = tuple("recovery:" + row["id"] + ":" + row["finding"]
                            for row in recovery_targets if row["kind"] == "SOURCE_REPAIR_REVIEW")
    weaknesses = tuple(dict.fromkeys((*recovery_faults, *weaknesses)))[:21]
    if not agent_review["available"]:
        weaknesses = ("unknown:canonical_agent_registry", *weaknesses)[:21]

    baseline = str(
        os.environ.get("RENDER_GIT_COMMIT")
        or os.environ.get("OAP_ENV_REVISION")
        or "unknown"
    )[:120]
    fingerprint_material = {
        "baseline": baseline,
        "weaknesses": weaknesses,
        "mode": MODE,
    }
    canonical = json.dumps(
        fingerprint_material,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )
    evidence_digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    core_observation = core.get("observation")
    if not isinstance(core_observation, Mapping):
        core_observation = {}
    smi_gate = smi.get("controlled_self_improvement_runtime")
    if not isinstance(smi_gate, Mapping):
        smi_gate = {}

    candidate: dict[str, Any] | None = None
    if weaknesses:
        candidate = {
            "candidate_id": f"rsi-{evidence_digest[:12]}",
            "baseline_version": baseline,
            "candidate_version": f"candidate-{evidence_digest[12:24]}",
            "evidence_digest": evidence_digest,
            "review_targets": weaknesses,
            "scope": "proposal_only",
            "reversible": True,
            "sandbox_passed": False,
            "promotion_ready": False,
        }

    bounded_job_receipt_verified = (
        core_observation.get("runtime_worker_fresh") is True
        and core_observation.get("runtime_ready") is True
        and core_observation.get("runtime_job_receipt_verified") is True
    )
    checkpoint = organism_runtime.revision_recovery_evidence(baseline)
    # A finite recovery sample does not establish continuous full-organism execution.
    continuous_cycle_proven = False
    governance_evidence_ready = bool(smi_gate.get("ready"))
    live_green = bool(
        not weaknesses and continuous_cycle_proven and governance_evidence_ready
    )

    return {
        "kind": "smi_governed_recursive_improvement_cycle",
        "generated_at": _now(),
        "mode": MODE,
        "light": "green" if live_green else "orange",
        "output_state": "SYSTEM_LOG_ONLY" if live_green else "REVIEW_REQUIRED",
        "baseline_version": baseline,
        "evidence_digest": evidence_digest,
        "weaknesses": weaknesses,
        **intelligence,
        "candidate": candidate,
        "proof": {
            "live_cycle_ran": True,
            "smi_gates_green": int(smi.get("gates_green", 0) or 0),
            "smi_gates_total": int(smi.get("gates_total", 0) or 0),
            "production_store_reachable": bool(
                completion.get("runtime_evidence", {}).get("store_reachable")
                if isinstance(completion.get("runtime_evidence"), Mapping)
                else False
            ),
            "bounded_job_receipt_verified": bounded_job_receipt_verified,
            "recovery_checkpoint": checkpoint,
            "continuous_cycle_proven": continuous_cycle_proven,
            "governance_evidence_ready": governance_evidence_ready,
            "sandbox_passed": False,
            "signed_approval_recorded": False,
            "promotion_executed": False,
            "hrm_record_created_by_this_view": False,
        },
        "layers": {
            "smi": smi,
            "oap_core": core,
            "organism": organism,
            "completion": completion,
        },
        "loop": LOOP_STAGES,
        "hard_locks": HARD_LOCKS,
        "recommendation": (
            "Review the evidence-bound candidate, run an isolated sandbox and issue "
            "a signed level-zero approval before any Living Kernel promotion."
            if candidate
            else "Maintain the current configuration and continue evidence observation."
        ),
        "human_authority_final": True,
        "independent_approval": False,
        "independent_execution": False,
        "independent_apply": False,
        "consequential_action": False,
        "no_fake_green": True,
    }
