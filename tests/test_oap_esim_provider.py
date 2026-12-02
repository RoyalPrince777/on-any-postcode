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


from mission_control.esim_provisioning import EsimProvisioningCore
from mission_control.oap_esim_provider import OapFirstPartyEsimProvider
from mission_control.oap_smdp import OapSmdpDevelopmentBoundary


class SafeBackend:
    def prepare_profile(self, *, profile_ref: str, subject_id: str) -> dict:
        return signed_result("prepare", profile_ref, "profile_prepared")
    def suspend_profile(self, *, profile_ref: str) -> dict:
        return signed_result("suspend", profile_ref, "profile_suspended")
    def resume_profile(self, *, profile_ref: str) -> dict:
        return signed_result("resume", profile_ref, "profile_resumed")
    def revoke_profile(self, *, profile_ref: str) -> dict:
        return signed_result("revoke", profile_ref, "profile_revoked")


def _available_core():
    provider = OapFirstPartyEsimProvider(OapSmdpDevelopmentBoundary(SafeBackend(), verifier=OapProfileReceiptVerifier(verification_key=KEY), receipt_claim=lambda receipt_id: None))
    core = EsimProvisioningCore(provider=provider, network_evidence_verifier=lambda request_id, profile_id, evidence_id: evidence_id == "network-proof-1" and bool(profile_id))
    item = core.request(subject_id="founder", purpose="for-me-first")
    core.approve(item["request_id"], founder_identity="founder")
    return core, core.provision(item["request_id"])


def test_first_party_smdp_drives_existing_lifecycle_to_available_only():
    _, available = _available_core()
    assert available["state"] == "available"
    assert available["provider_name"] == "oap-first-party-smdp"
    assert available["provider_profile_id"] == available["request_id"]
    assert available["state"] != "active"


def test_secure_suspend_resume_requires_fresh_network_truth():
    core, available = _available_core()
    active = core.confirm_network_registration(
        available["request_id"], evidence_id="network-proof-1", session_established=True
    )
    assert active["state"] == "active"
    assert core.suspend(active["request_id"])["state"] == "suspended"
    resumed = core.resume(active["request_id"])
    assert resumed["state"] == "available"
    assert resumed["state"] != "active"


def test_secure_revoke_is_terminal():
    core, available = _available_core()
    revoked = core.revoke(available["request_id"])
    assert revoked["state"] == "revoked"
