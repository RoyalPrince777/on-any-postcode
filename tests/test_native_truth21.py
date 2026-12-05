"""Zero Fake Green checks for canonical SMI Mind/Body/Soul Truth Mode."""

from mission_control.native_truth21 import project_native_truth21


JOB = {
    "job_id": "11111111-1111-4111-8111-111111111111",
    "revision": "a" * 40,
    "test_status": "passed",
}


def _proof(**overrides):
    value = {
        "status": "Verified",
        "job_id": JOB["job_id"],
        "revision": JOB["revision"],
        "evidence_ref": "oap_runtime_receipts:33333333-3333-4333-8333-333333333333",
        "independently_verified": True,
        "commander_accepted": True,
        "guardian_hrm_passed": True,
    }
    value.update(overrides)
    return value


def test_all_21_checks_remain_unknown_without_runtime_proof():
    result = project_native_truth21(engineering_receipt=JOB)
    assert len(result["checks"]) == 21
    assert result["counts"] == {
        "Verified": 0, "Incomplete": 0, "Failed": 0, "Unknown": 21,
    }
    assert result["fully_verified"] is False
    assert result["individual_native_workers_claimed"] is False
    assert len({check["id"] for check in result["checks"]}) == 21
    assert sum(check["plane"] == "Mind" for check in result["checks"]) == 7
    assert sum(check["plane"] == "Body" for check in result["checks"]) == 7
    assert sum(check["plane"] == "Soul" for check in result["checks"]) == 7


def test_one_exact_verified_gate_does_not_make_all_21_green():
    result = project_native_truth21(
        engineering_receipt=JOB,
        gate_receipts={"body.execution": _proof()},
    )
    assert result["counts"]["Verified"] == 1
    assert result["counts"]["Unknown"] == 20
    assert result["fully_verified"] is False


def test_forged_or_incomplete_evidence_does_not_promote_native_state():
    for invalid in (
        {"independently_verified": False},
        {"commander_accepted": False},
        {"guardian_hrm_passed": False},
        {"revision": "b" * 40},
        {"job_id": "22222222-2222-4222-8222-222222222222"},
        {"evidence_ref": ""},
    ):
        result = project_native_truth21(
            engineering_receipt=JOB,
            gate_receipts={"body.execution": _proof(**invalid)},
        )
        assert result["counts"]["Verified"] == 0
        assert result["counts"]["Unknown"] == 21


def test_explicit_failure_or_incomplete_requires_matching_provenance():
    receipts = {
        "mind.evidence": _proof(status="Failed"),
        "soul.guardian_safety": _proof(status="Incomplete"),
        "body.verification": _proof(status="Failed", revision="b" * 40),
    }
    result = project_native_truth21(engineering_receipt=JOB, gate_receipts=receipts)
    assert result["counts"] == {
        "Verified": 0, "Incomplete": 1, "Failed": 1, "Unknown": 19,
    }


def test_malformed_inputs_fail_closed():
    result = project_native_truth21(
        engineering_receipt={"revision": "a" * 40, "test_status": "passed"},
        gate_receipts={"body.execution": _proof()},
    )
    assert result["counts"]["Verified"] == 0
    assert result["counts"]["Unknown"] == 21
    result = project_native_truth21(
        engineering_receipt=JOB,
        gate_receipts={"body.execution": [], "mind.context": "live"},
    )
    assert result["counts"]["Unknown"] == 21
