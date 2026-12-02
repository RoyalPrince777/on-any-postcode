"""First-party OAP SM-DP+ development boundary.

Control-plane contract only. Secret profile/authentication material stays behind the
injected secure backend; this module accepts only opaque attestations.
"""
from __future__ import annotations

import dataclasses
import typing

from .oap_profile_receipts import OapProfileReceiptVerifier


class SecureProfileBackend(typing.Protocol):
    def prepare_profile(self, *, profile_ref: str, subject_id: str) -> dict: ...
    def suspend_profile(self, *, profile_ref: str) -> dict: ...
    def resume_profile(self, *, profile_ref: str) -> dict: ...
    def revoke_profile(self, *, profile_ref: str) -> dict: ...


@dataclasses.dataclass(frozen=True)
class ProfileMetadata:
    profile_ref: str
    subject_id: str
    state: str
    backend_attestation: str


class OapSmdpDevelopmentBoundary:
    def __init__(self, backend: SecureProfileBackend | None = None, *, verifier: OapProfileReceiptVerifier | None = None, receipt_claim: typing.Callable[[str], None] | None = None) -> None:
        self.backend = backend
        self.verifier = verifier
        self.receipt_claim = receipt_claim

    def _validate_result(self, result: dict, *, confirmation: str, operation: str, profile_ref: str) -> str:
        forbidden = {
            "ki", "opc", "op", "k", "private_key", "profile_secret",
            "authentication_key", "secret", "activation_code",
        }
        if forbidden.intersection(str(key).lower() for key in result):
            raise RuntimeError("secret_material_crossed_boundary")
        if set(result) != {confirmation, "backend_receipt"} or result.get(confirmation) is not True:
            raise RuntimeError(f"{confirmation}_not_confirmed")
        if self.verifier is None:
            raise RuntimeError("backend_receipt_verifier_not_configured")
        receipt_id = self.verifier.verify(receipt=result["backend_receipt"], operation=operation, profile_ref=profile_ref)
        if self.receipt_claim is None:
            raise RuntimeError("backend_receipt_store_not_configured")
        self.receipt_claim(receipt_id)
        return receipt_id

    def _require_backend(self) -> SecureProfileBackend:
        if self.backend is None:
            raise RuntimeError("secure_profile_backend_not_configured")
        if self.verifier is None:
            raise RuntimeError("backend_receipt_verifier_not_configured")
        if self.receipt_claim is None:
            raise RuntimeError("backend_receipt_store_not_configured")
        return self.backend

    def prepare(self, *, profile_ref: str, subject_id: str) -> dict:
        profile_ref = str(profile_ref or "").strip()
        subject_id = str(subject_id or "").strip()
        if not profile_ref:
            raise ValueError("profile_ref_required")
        if not subject_id:
            raise ValueError("subject_id_required")
        result = self._require_backend().prepare_profile(
            profile_ref=profile_ref, subject_id=subject_id
        )
        attestation = self._validate_result(result, confirmation="profile_prepared", operation="prepare", profile_ref=profile_ref)
        return dataclasses.asdict(ProfileMetadata(
            profile_ref=profile_ref,
            subject_id=subject_id,
            state="profile_created",
            backend_attestation=attestation,
        ))

    def suspend(self, *, profile_ref: str) -> dict:
        result = self._require_backend().suspend_profile(profile_ref=profile_ref)
        return {"suspended": True, "backend_attestation": self._validate_result(
            result, confirmation="profile_suspended", operation="suspend", profile_ref=profile_ref
        )}

    def resume(self, *, profile_ref: str) -> dict:
        result = self._require_backend().resume_profile(profile_ref=profile_ref)
        return {"resumed": True, "backend_attestation": self._validate_result(
            result, confirmation="profile_resumed", operation="resume", profile_ref=profile_ref
        )}

    def revoke(self, *, profile_ref: str) -> dict:
        result = self._require_backend().revoke_profile(profile_ref=profile_ref)
        return {"revoked": True, "backend_attestation": self._validate_result(
            result, confirmation="profile_revoked", operation="revoke", profile_ref=profile_ref
        )}


BOUNDARY = OapSmdpDevelopmentBoundary()
