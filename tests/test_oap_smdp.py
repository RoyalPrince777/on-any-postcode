import hashlib
import hmac
import json

from mission_control.oap_profile_receipts import OapProfileReceiptVerifier

KEY = b"test-only-key-material-32-bytes!!"


def signed_result(operation, profile_ref, confirmation):
    receipt = {"operation": operation, "profile_ref": profile_ref, "receipt_id": operation + "-receipt"}
    message = json.dumps(receipt, sort_keys=True, separators=(",", ":")).encode()
    receipt["signature"] = hmac.new(KEY, message, hashlib.sha256).hexdigest()
    return {confirmation: True, "backend_receipt": receipt}


import pytest

from mission_control.oap_smdp import OapSmdpDevelopmentBoundary


class SafeBackend:
    def prepare_profile(self, *, profile_ref: str, subject_id: str) -> dict:
        return signed_result("prepare", profile_ref, "profile_prepared")


class LeakyBackend:
    def prepare_profile(self, *, profile_ref: str, subject_id: str) -> dict:
        return {
            "profile_prepared": True,
            "backend_attestation": "bad",
            "ki": "must-never-enter-control-plane",
        }


def test_smdp_boundary_fails_closed_without_secure_backend():
    boundary = OapSmdpDevelopmentBoundary()
    try:
        boundary.prepare(profile_ref="OAP-ESIM-000001", subject_id="founder")
    except RuntimeError as exc:
        assert str(exc) == "secure_profile_backend_not_configured"
    else:
        raise AssertionError("SM-DP+ boundary must fail closed")


def test_smdp_boundary_returns_only_non_secret_metadata():
    boundary = OapSmdpDevelopmentBoundary(SafeBackend(), verifier=OapProfileReceiptVerifier(verification_key=KEY), receipt_claim=lambda receipt_id: None)
    result = boundary.prepare(profile_ref="OAP-ESIM-000001", subject_id="founder")
    assert result == {
        "profile_ref": "OAP-ESIM-000001",
        "subject_id": "founder",
        "state": "profile_created",
        "backend_attestation": "prepare-receipt",
    }


def test_smdp_boundary_rejects_secret_material():
    boundary = OapSmdpDevelopmentBoundary(LeakyBackend(), verifier=OapProfileReceiptVerifier(verification_key=KEY), receipt_claim=lambda receipt_id: None)
    try:
        boundary.prepare(profile_ref="OAP-ESIM-000001", subject_id="founder")
    except RuntimeError as exc:
        assert str(exc) == "secret_material_crossed_boundary"
    else:
        raise AssertionError("secret material must never cross into the control plane")


def test_missing_verifier_blocks_backend_call():
    with pytest.raises(RuntimeError, match="backend_receipt_verifier_not_configured"):
        OapSmdpDevelopmentBoundary(SafeBackend()).prepare(profile_ref="p", subject_id="s")


def test_forged_receipt_rejected():
    class ForgedBackend(SafeBackend):
        def prepare_profile(self, *, profile_ref, subject_id):
            result = super().prepare_profile(profile_ref=profile_ref, subject_id=subject_id)
            result["backend_receipt"]["signature"] = "0" * 64
            return result
    boundary = OapSmdpDevelopmentBoundary(ForgedBackend(), verifier=OapProfileReceiptVerifier(verification_key=KEY), receipt_claim=lambda receipt_id: None)
    with pytest.raises(PermissionError, match="backend_receipt_signature_invalid"):
        boundary.prepare(profile_ref="p", subject_id="s")
