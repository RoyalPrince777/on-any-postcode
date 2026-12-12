"""Truth Mode for the canonical 7 Mind + 7 Body + 7 Soul native governance checks.

Read-only projection of evidence supplied by the existing Organiser. This
module neither spawns 21 workers nor equates CI or a role definition with
running native execution.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .hrm_agent_lifecycle import BODY_7, MIND_7, SOUL_7

PLANES = (("Mind", MIND_7), ("Body", BODY_7), ("Soul", SOUL_7))
TRUTH_STATES = frozenset({"Verified", "Incomplete", "Failed", "Unknown"})


def project_native_truth21(
    *,
    engineering_receipt: Mapping[str, Any] | None = None,
    gate_receipts: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Project 21 canonical checks; no Green without exact attributable proof.

    gate_receipts may contain per-check independently verified evidence from a
    future canonical HRM/Commander producer. No such producer is assumed here.
    """
    job = engineering_receipt if isinstance(engineering_receipt, Mapping) else {}
    supplied = gate_receipts if isinstance(gate_receipts, Mapping) else {}
    revision = str(job.get("revision") or "")
    job_id = str(job.get("job_id") or "")
    checks: list[dict[str, Any]] = []
    for plane, names in PLANES:
        for name in names:
            check_id = f"{plane.lower()}.{name}"
            proof = supplied.get(check_id)
            state = "Unknown"
            evidence_ref = ""
            if isinstance(proof, Mapping):
                claimed = str(proof.get("status") or "")
                matched = (
                    bool(job_id)
                    and len(revision) == 40
                    and proof.get("job_id") == job_id
                    and proof.get("revision") == revision
                    and isinstance(proof.get("evidence_ref"), str)
                    and bool(proof.get("evidence_ref"))
                )
                if matched and claimed in {"Incomplete", "Failed"}:
                    state = claimed
                    evidence_ref = str(proof["evidence_ref"])
                elif (
                    matched
                    and claimed == "Verified"
                    and proof.get("independently_verified") is True
                    and proof.get("commander_accepted") is True
                    and proof.get("guardian_hrm_passed") is True
                ):
                    state = "Verified"
                    evidence_ref = str(proof["evidence_ref"])
            checks.append({
                "id": check_id,
                "plane": plane,
                "name": name.replace("_", " ").title(),
                "status": state,
                "evidence_ref": evidence_ref,
                "native_worker_verified": state == "Verified",
            })
    assert len(checks) == 21
    counts = {state: sum(item["status"] == state for item in checks)
              for state in ("Verified", "Incomplete", "Failed", "Unknown")}
    return {
        "canonical_contract": "7-7-7",
        "checks": tuple(checks),
        "counts": counts,
        "fully_verified": counts["Verified"] == 21,
        "individual_native_workers_claimed": False,
        "engineering_test_status": str(job.get("test_status", "Unknown")),
        "evidence_origin": "existing_owner_scoped_organiser_receipts",
        "human_authority_final": True,
    }
