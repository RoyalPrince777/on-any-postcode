"""Governed OAP Studio media-generation provider adapter.

Provider calls are optional execution backends, never authority. Missing credentials,
unsupported inputs, provider errors, and incomplete video jobs fail closed. Secret
values and raw prompts are never returned by status().
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from collections import OrderedDict
from pathlib import Path
from typing import Any
from urllib import request as urlrequest
from urllib.error import HTTPError, URLError

from PIL import Image

OPENAI_BASE_URL = "https://api.openai.com/v1"
IMAGE_MODEL = os.environ.get("OAP_STUDIO_IMAGE_MODEL", "gpt-image-2").strip() or "gpt-image-2"
VIDEO_MODEL = os.environ.get("OAP_STUDIO_VIDEO_MODEL", "sora-2").strip() or "sora-2"
MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_VIDEO_BYTES = 100 * 1024 * 1024
MAX_IMAGE_PIXELS = 16_777_216

_VIDEO_ID = re.compile(r"video_[A-Za-z0-9_-]{1,128}")


def _validated_video_id(value: object) -> str:
    """Require a bounded provider identifier, not a URL or path segment."""
    candidate = str(value or "")
    if not _VIDEO_ID.fullmatch(candidate):
        raise ValueError("studio_video_id_invalid")
    return candidate


def _mp4_container_valid(data: bytes) -> bool:
    """Check MP4 signature; a decoder probe is still needed for full certification."""
    return (
        len(data) >= 16
        and 16 <= int.from_bytes(data[:4], "big") <= len(data)
        and data[4:8] == b"ftyp"
    )



def _key() -> str:
    return os.environ.get("OPENAI_API_KEY", "").strip()


def status() -> dict[str, Any]:
    configured = bool(_key())
    return {
        "provider": "openai",
        "configured": configured,
        "image_model": IMAGE_MODEL,
        "video_model": VIDEO_MODEL,
        "imagine_ready": configured,
        "edit_image_ready": configured,
        "refine_image_ready": configured,
        "scene_builder_ready": configured,
        "bring_alive_ready": configured,
        "provider_is_authority": False,
        "execution_authority_expanded": False,
        "human_authority_final": True,
    }


def _json_call(path: str, payload: dict[str, Any], *, method: str = "POST") -> dict[str, Any]:
    key = _key()
    if not key:
        raise RuntimeError("studio_generation_provider_unconfigured")
    req = urlrequest.Request(
        OPENAI_BASE_URL + path,
        data=json.dumps(payload).encode("utf-8") if method != "GET" else None,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
        method=method,
    )
    try:
        with urlrequest.urlopen(req, timeout=120) as response:
            return json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        raise RuntimeError("studio_generation_provider_unavailable") from exc


def _multipart_call(path: str, fields: dict[str, str], *, file_field: tuple[str, str, str, bytes] | None = None) -> dict[str, Any]:
    key = _key()
    if not key:
        raise RuntimeError("studio_generation_provider_unconfigured")
    boundary = "oapstudio" + uuid.uuid4().hex
    body = bytearray()
    for name, value in fields.items():
        body.extend(f"--{boundary}\r\n".encode())
        body.extend(f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode())
        body.extend(str(value).encode("utf-8"))
        body.extend(b"\r\n")
    if file_field is not None:
        name, filename, mime, raw = file_field
        body.extend(f"--{boundary}\r\n".encode())
        body.extend(
            f'Content-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'.encode()
        )
        body.extend(f"Content-Type: {mime}\r\n\r\n".encode())
        body.extend(raw)
        body.extend(b"\r\n")
    body.extend(f"--{boundary}--\r\n".encode())
    req = urlrequest.Request(
        OPENAI_BASE_URL + path,
        data=bytes(body),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        method="POST",
    )
    try:
        with urlrequest.urlopen(req, timeout=120) as response:
            return json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        raise RuntimeError("studio_generation_provider_unavailable") from exc


def _verified_image_metadata(encoded: str, mime: str) -> dict[str, Any]:
    """Validate bounded image bytes and fully decode pixels before proof."""
    if not encoded or len(encoded) > 4 * ((MAX_IMAGE_BYTES + 2) // 3):
        raise ValueError("studio_image_size_invalid")
    raw = base64.b64decode(encoded, validate=True)
    if not raw or len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("studio_image_size_invalid")
    expected = {"image/png": "PNG", "image/jpeg": "JPEG", "image/webp": "WEBP"}[mime]
    try:
        with Image.open(io.BytesIO(raw)) as image:
            width, height = image.size
            if (image.format != expected or width <= 0 or height <= 0
                    or width * height > MAX_IMAGE_PIXELS
                    or getattr(image, "n_frames", 1) != 1):
                raise ValueError("studio_image_format_invalid")
            image.verify()
        with Image.open(io.BytesIO(raw)) as image:
            image.load()
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("studio_image_decode_failed") from exc
    return {
        "artifact_sha256": hashlib.sha256(raw).hexdigest(),
        "artifact_size_bytes": len(raw),
        "width": width,
        "height": height,
        "artifact_verification": "decoded_image_pixels",
        "full_live_certificate": False,
    }


def _generated_image_metadata(encoded: str) -> dict[str, Any]:
    if not encoded:
        raise RuntimeError("studio_generation_artifact_missing")
    try:
        return _verified_image_metadata(encoded, "image/png")
    except (ValueError, TypeError) as exc:
        raise RuntimeError("studio_generation_artifact_invalid") from exc


def generate_image(prompt: str, *, size: str = "1024x1024") -> dict[str, Any]:
    clean = str(prompt or "").strip()[:4000]
    if not clean:
        raise ValueError("studio_prompt_required")
    payload = _json_call(
        "/images/generations",
        {"model": IMAGE_MODEL, "prompt": clean, "size": size, "output_format": "png"},
    )
    data = payload.get("data") or []
    first = data[0] if data and isinstance(data[0], dict) else {}
    b64 = str(first.get("b64_json") or "")
    proof = _generated_image_metadata(b64)
    return {
        "kind": "image",
        "model": IMAGE_MODEL,
        "mime_type": "image/png",
        "b64_json": b64,
        **proof,
        "artifact_proven": True,
        "provider_is_authority": False,
    }


def edit_image(
    prompt: str,
    *,
    source_image_data: str,
    input_fidelity: str = "high",
    size: str = "auto",
) -> dict[str, Any]:
    """Edit one source image through the canonical GPT Image edit endpoint.

    The source is validated locally first, then sent as a data URL. High input
    fidelity is the default because Studio's character-continuity workflow must
    preserve identity and distinctive visual details wherever the provider can.
    """

    clean = str(prompt or "").strip()[:32000]
    if not clean:
        raise ValueError("studio_prompt_required")
    source = str(source_image_data or "").strip()
    _decode_image_data_url(source)
    fidelity = str(input_fidelity or "high").strip().lower()
    if fidelity not in {"high", "low"}:
        raise ValueError("studio_input_fidelity_invalid")
    payload = _json_call(
        "/images/edits",
        {
            "model": IMAGE_MODEL,
            "images": [{"image_url": source}],
            "prompt": clean,
            "input_fidelity": fidelity,
            "size": str(size or "auto"),
            "output_format": "png",
        },
    )
    data = payload.get("data") or []
    first = data[0] if data and isinstance(data[0], dict) else {}
    b64 = str(first.get("b64_json") or "")
    proof = _generated_image_metadata(b64)
    return {
        "kind": "image",
        "model": IMAGE_MODEL,
        "mime_type": "image/png",
        "b64_json": b64,
        **proof,
        "artifact_proven": True,
        "provider_is_authority": False,
        "input_fidelity": fidelity,
        "source_reference_used": True,
    }


def _decode_image_data_url(value: str) -> tuple[str, bytes]:
    clean = str(value or "").strip()
    if not clean.startswith("data:image/") or ";base64," not in clean:
        raise ValueError("studio_source_image_data_required")
    header, encoded = clean.split(",", 1)
    mime = header[5:].split(";", 1)[0].lower()
    if mime not in {"image/png", "image/jpeg", "image/webp"}:
        raise ValueError("studio_source_image_type_unsupported")
    try:
        _verified_image_metadata(encoded, mime)
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError("studio_source_image_invalid") from exc
    if not raw or len(raw) > MAX_IMAGE_BYTES:
        raise ValueError("studio_source_image_invalid")
    return mime, raw


def create_video(prompt: str, *, source_image_data: str = "", seconds: str = "4", size: str = "720x1280") -> dict[str, Any]:
    clean = str(prompt or "").strip()[:4000]
    if not clean:
        raise ValueError("studio_prompt_required")
    # The video API accepts concrete size/seconds, not a freeform FPS field.
    # Fail closed instead of rendering portrait for a requested 16:9 scene.
    seconds = str(seconds)
    size = str(size)
    if seconds not in {"4", "8", "12"}:
        raise ValueError("studio_video_seconds_unsupported")
    if size not in {"720x1280", "1280x720"}:
        raise ValueError("studio_video_size_unsupported")
    file_field = None
    if source_image_data:
        mime, raw = _decode_image_data_url(source_image_data)
        suffix = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}[mime]
        file_field = ("input_reference", f"oap-studio-reference.{suffix}", mime, raw)
    payload = _multipart_call(
        "/videos",
        {"model": VIDEO_MODEL, "prompt": clean, "seconds": seconds, "size": size},
        file_field=file_field,
    )
    video_id = str(payload.get("id") or "")
    state = str(payload.get("status") or "")
    if not video_id:
        raise RuntimeError("studio_generation_job_missing")
    video_id = _validated_video_id(video_id)
    return {
        "kind": "video_job",
        "id": video_id,
        "model": str(payload.get("model") or VIDEO_MODEL),
        "status": state,
        "progress": int(payload.get("progress") or 0),
        "artifact_proven": False,
        "provider_completed": state == "completed",
        "provider_is_authority": False,
    }


def _verify_video_bytes(body: bytes) -> None:
    """Require actual decoded video frames, not just a container signature."""
    if not body or len(body) > MAX_VIDEO_BYTES or not _mp4_container_valid(body):
        raise RuntimeError("studio_video_content_invalid")
    binary = shutil.which("ffmpeg")
    if not binary:
        raise RuntimeError("studio_video_decoder_unavailable")
    try:
        with tempfile.TemporaryDirectory(prefix="oap-studio-proof-") as directory:
            path = Path(directory) / "artifact.mp4"
            path.write_bytes(body)
            result = subprocess.run(
                [binary, "-nostdin", "-v", "error", "-xerror",
                 "-protocol_whitelist", "file,pipe", "-f", "mov",
                 "-enable_drefs", "0", "-threads", "1", "-i", str(path),
                 "-map", "0:v:0", "-an", "-sn", "-dn", "-progress", "pipe:1",
                 "-nostats", "-f", "null", "-"],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL, text=True, timeout=45, check=False,
            )
        frames = [int(line.split("=", 1)[1]) for line in result.stdout.splitlines()
                  if line.startswith("frame=")]
        if result.returncode or not frames or max(frames) <= 0:
            raise RuntimeError("studio_video_decode_failed")
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError("studio_video_decode_failed") from exc


# Only short-lived integrity evidence is retained, never media bytes or job IDs.
_VIDEO_PROOF_TTL_SECONDS = 300
_VIDEO_PROOF_MAX_ENTRIES = 32
_video_proof_lock = threading.Lock()
_video_proofs: OrderedDict[str, float] = OrderedDict()


def _verify_video_content_once(body: bytes) -> None:
    """Reuse a recent successful decode only for byte-identical media."""
    if not body or len(body) > MAX_VIDEO_BYTES or not _mp4_container_valid(body):
        raise RuntimeError("studio_video_content_invalid")
    digest = hashlib.sha256(body).hexdigest()
    with _video_proof_lock:
        now = time.monotonic()
        expires = _video_proofs.get(digest, 0)
        if expires > now:
            _video_proofs.move_to_end(digest)
            return
        _video_proofs.pop(digest, None)
    # No lock during expensive decoding; failed decodes never enter the cache.
    _verify_video_bytes(body)
    with _video_proof_lock:
        _video_proofs[digest] = time.monotonic() + _VIDEO_PROOF_TTL_SECONDS
        _video_proofs.move_to_end(digest)
        while len(_video_proofs) > _VIDEO_PROOF_MAX_ENTRIES:
            _video_proofs.popitem(last=False)


def video_content(video_id: str) -> tuple[bytes, str]:
    """Fetch one completed provider video through the governed first-party boundary."""

    clean_id = _validated_video_id(video_id)
    key = _key()
    if not key:
        raise RuntimeError("studio_generation_provider_unconfigured")
    req = urlrequest.Request(
        f"{OPENAI_BASE_URL}/videos/{clean_id}/content",
        headers={
            "Authorization": f"Bearer {key}",
            "Accept": "video/mp4,application/octet-stream",
            "User-Agent": "ON-ANY-POSTCODE-Studio/1.0",
        },
        method="GET",
    )
    try:
        with urlrequest.urlopen(req, timeout=120) as response:
            body = response.read(MAX_VIDEO_BYTES + 1)
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise RuntimeError("studio_generation_provider_unavailable") from exc
    if not body or len(body) > MAX_VIDEO_BYTES or not _mp4_container_valid(body):
        raise RuntimeError("studio_video_content_invalid")
    _verify_video_content_once(body)
    return body, "video/mp4"


def video_status(video_id: str, *, verify_artifact: bool = True) -> dict[str, Any]:
    clean_id = _validated_video_id(video_id)
    payload = _json_call(f"/videos/{clean_id}", {}, method="GET")
    state = str(payload.get("status") or "")
    result = {
        "kind": "video_job",
        "id": clean_id,
        "model": str(payload.get("model") or VIDEO_MODEL),
        "status": state,
        "progress": int(payload.get("progress") or 0),
        "provider_completed": state == "completed",
        "artifact_proven": False,
        "content_path": None,
        "provider_is_authority": False,
        "full_live_certificate": False,
    }
    if state == "completed" and verify_artifact:
        try:
            body, _ = video_content(clean_id)
        except RuntimeError:
            result["artifact_verification"] = "failed_or_unavailable"
        else:
            result.update(
                artifact_proven=True,
                artifact_verification="decoded_video_frames",
                artifact_sha256=hashlib.sha256(body).hexdigest(),
                artifact_size_bytes=len(body),
                content_path=f"/videos/{clean_id}/content",
            )
    return result
