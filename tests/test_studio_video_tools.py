"""Local media-preparation boundaries; no production worker required."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from mission_control import studio_video_tools


def test_probe_rejects_source_outside_owner_root(tmp_path):
    root = tmp_path / "owner"
    root.mkdir()
    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"some data")
    with pytest.raises(ValueError, match="unowned_path"):
        studio_video_tools.probe_owned_video(root=root, source=outside)


def test_probe_reads_metadata_without_provider(monkeypatch, tmp_path):
    src = tmp_path / "clip.mp4"
    src.write_bytes(b"source video data")
    calls = []
    def fake_run(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(stdout=json.dumps({
            "streams": [
                {"codec_type": "video", "width": 720, "height": 1280},
                {"codec_type": "audio"},
            ],
            "format": {"duration": "30.17"},
        }))
    monkeypatch.setattr(studio_video_tools.subprocess, "run", fake_run)
    assert studio_video_tools.probe_owned_video(root=tmp_path, source=src) == {
        "duration_seconds": 30.17, "width": 720, "height": 1280,
        "audio_present": True, "size_bytes": len(b"source video data"),
        "source_verified_in_root": True,
    }
    assert calls[0][0] == "ffprobe"


def test_normalise_uses_bounded_argv_and_not_a_shell(monkeypatch, tmp_path):
    src = tmp_path / "source.mp4"
    src.write_bytes(b"source video data")
    output = tmp_path / "output"
    output.mkdir()
    probe_calls = []
    def fake_probe(*, root, source):
        probe_calls.append(source)
        return {"duration_seconds": 30.17 if source == src else 29.7}
    commands = []
    def fake_run(command, **kwargs):
        commands.append((command, kwargs))
        (output / "safe_clip.mp4").write_bytes(b"rendered")
    monkeypatch.setattr(studio_video_tools, "probe_owned_video", fake_probe)
    monkeypatch.setattr(studio_video_tools.subprocess, "run", fake_run)
    result = studio_video_tools.normalise_swap_source(
        owner_root=tmp_path, source=src, output_root=output,
        output_name="safe_clip",
    )
    cmd, opts = commands[0]
    assert cmd[0] == "ffmpeg"
    assert cmd[cmd.index("-t") + 1] == "29.700"
    assert "shell" not in opts
    assert result["is_character_swap"] is False
    assert result["publishing_granted"] is False
    assert len(probe_calls) == 2


@pytest.mark.parametrize("name", ["../escape", "foo.mp4", "", "a/b", "my clip"])
def test_normalise_rejects_unsafe_output_names(tmp_path, name):
    with pytest.raises(ValueError, match="output_name_invalid"):
        studio_video_tools.normalise_swap_source(
            owner_root=tmp_path, source=Path("/nonexistent"),
            output_root=tmp_path, output_name=name,
        )


def test_scene_21_rejects_wrong_clip_count(tmp_path):
    with pytest.raises(ValueError, match="requires_seven_clips"):
        studio_video_tools.assemble_scene_21(
            owner_root=tmp_path, sources=(), output_name="scene",
        )


def test_scene_21_rejects_duplicate_source(tmp_path):
    clip = tmp_path / "clip.mp4"
    clip.write_bytes(b"source")
    with pytest.raises(ValueError, match="distinct_clips"):
        studio_video_tools.assemble_scene_21(
            owner_root=tmp_path, sources=(clip,) * 7, output_name="scene",
        )


@pytest.mark.parametrize(("profile", "width", "height", "with_audio"), [
    ("standard", 1280, 720, False), ("cinema", 1920, 1080, True),
    ("cinema_vertical", 1080, 1920, False),
])
def test_scene_21_real_ffmpeg_picture_edit(tmp_path, profile, width, height, with_audio):
    import shutil
    import subprocess

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("local FFmpeg unavailable")
    sources = []
    for i, color in enumerate(("red", "green", "blue", "yellow", "white", "black", "purple")):
        path = tmp_path / f"shot{i}.mp4"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
             f"color=c={color}:s=160x90:r=24:d=4", "-c:v", "libx264",
             "-pix_fmt", "yuv420p", str(path)],
            check=True, capture_output=True, timeout=30,
        )
        sources.append(path)
    soundtrack = None
    if with_audio:
        soundtrack = tmp_path / "owned.wav"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
             "sine=frequency=440:duration=2", str(soundtrack)],
            check=True, capture_output=True, timeout=30,
        )
    result = studio_video_tools.assemble_scene_21(
        owner_root=tmp_path, sources=tuple(sources), output_name="scene", profile=profile,
        soundtrack=soundtrack,
    )
    assert (result["width"], result["height"]) == (width, height)
    assert result["native_source_resolution_verified"] is False
    assert result["cinematic_quality_verified"] is False
    assert result["duration_seconds"] == 21
    assert result["frame_count"] == 504
    assert result["picture_edit_verified"] is True
    assert result["soundtrack_mux_verified"] is with_audio
    assert result["audio_mastered"] is False
    assert result["identity_verified"] is False
    assert result["published"] is False
    assert len(result["sha256"]) == 64
    assert (tmp_path / "scene.mp4").is_file()
    with pytest.raises(ValueError, match="output_exists"):
        studio_video_tools.assemble_scene_21(
            owner_root=tmp_path, sources=tuple(sources), output_name="scene",
        )


def test_scene_21_rejects_unsupported_profile(tmp_path):
    with pytest.raises(ValueError, match="profile_unsupported"):
        studio_video_tools.assemble_scene_21(
            owner_root=tmp_path, sources=(), output_name="scene", profile="arbitrary",
        )


def test_local_mp4_rejects_truncated_duration(tmp_path):
    import shutil
    import subprocess

    from mission_control.studio_local_media import StudioRenderUnavailable, _verify_mp4

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("local FFmpeg unavailable")
    clip = tmp_path / "short.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
         "color=c=black:s=160x90:r=24:d=1", "-c:v", "libx264",
         "-pix_fmt", "yuv420p", str(clip)],
        check=True, capture_output=True, timeout=30,
    )
    _verify_mp4(clip, expected_seconds=1)
    with pytest.raises(StudioRenderUnavailable, match="studio_mp4_probe_invalid"):
        _verify_mp4(clip, expected_seconds=4)
    with pytest.raises(StudioRenderUnavailable, match="studio_mp4_probe_invalid"):
        _verify_mp4(clip, expected_seconds=0.5)


def test_provider_completed_is_not_artifact_proof(monkeypatch):
    from mission_control import studio_media_backend as backend

    monkeypatch.setattr(backend, "_json_call", lambda *a, **k: {"status": "completed"})
    monkeypatch.setattr(backend, "_multipart_call", lambda *a, **k: {
        "id": "video_test", "status": "completed",
    })
    assert backend.create_video("test")["artifact_proven"] is False
    assert backend.video_status("video_test", verify_artifact=False)["artifact_proven"] is False

    def unavailable(*args):
        raise RuntimeError("studio_video_decode_failed")

    monkeypatch.setattr(backend, "video_content", unavailable)
    result = backend.video_status("video_test")
    assert result["provider_completed"] is True
    assert result["artifact_proven"] is False
    assert result["content_path"] is None


def test_provider_video_decode_requires_real_frames(tmp_path, monkeypatch):
    import shutil
    import subprocess

    from mission_control import studio_media_backend as backend

    if not shutil.which("ffmpeg"):
        pytest.skip("local FFmpeg unavailable")
    with pytest.raises(RuntimeError, match="studio_video_decode_failed"):
        backend._verify_video_bytes(bytes.fromhex("000000106674797069736f6d30303030"))
    clip = tmp_path / "valid.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
         "color=c=black:s=160x90:r=24:d=1", "-c:v", "libx264",
         "-pix_fmt", "yuv420p", str(clip)],
        check=True, capture_output=True, timeout=30,
    )
    body = clip.read_bytes()
    backend._verify_video_bytes(body)
    monkeypatch.setattr(backend, "_json_call", lambda *a, **k: {"status": "completed"})
    monkeypatch.setattr(backend, "video_content", lambda *a: (body, "video/mp4"))
    result = backend.video_status("video_test")
    assert result["artifact_proven"] is True
    assert result["artifact_size_bytes"] == len(body)
    assert len(result["artifact_sha256"]) == 64
    assert result["full_live_certificate"] is False


def test_generated_image_requires_decoded_png(monkeypatch):
    import base64
    import io

    from PIL import Image

    from mission_control import studio_media_backend as backend

    def encode(fmt):
        buf = io.BytesIO()
        Image.new("RGB", (16, 12), "gold").save(buf, format=fmt)
        return base64.b64encode(buf.getvalue()).decode("ascii")

    png = encode("PNG")
    for bad in ("not base64!", "ZmFrZQ==", encode("JPEG"), png[:40]):
        monkeypatch.setattr(backend, "_json_call", lambda *a, bad=bad, **k: {
            "data": [{"b64_json": bad}],
        })
        with pytest.raises(RuntimeError, match="studio_generation_artifact_invalid"):
            backend.generate_image("test")
        with pytest.raises(RuntimeError, match="studio_generation_artifact_invalid"):
            backend.edit_image("test", source_image_data="data:image/png;base64," + png)

    monkeypatch.setattr(backend, "_json_call", lambda *a, **k: {
        "data": [{"b64_json": png}],
    })
    for result in (backend.generate_image("test"), backend.edit_image(
        "test", source_image_data="data:image/png;base64," + png,
    )):
        assert result["artifact_proven"] is True
        assert result["artifact_verification"] == "decoded_image_pixels"
        assert (result["width"], result["height"]) == (16, 12)
        assert len(result["artifact_sha256"]) == 64
        assert result["full_live_certificate"] is False

    with pytest.raises(ValueError, match="studio_source_image_invalid"):
        backend.edit_image("test", source_image_data="data:image/png;base64,ZmFrZQ==")


def test_image_pixel_limit(monkeypatch):
    import base64
    import io

    from PIL import Image

    from mission_control import studio_media_backend as backend

    buf = io.BytesIO()
    Image.new("RGB", (16, 12)).save(buf, format="PNG")
    monkeypatch.setattr(backend, "MAX_IMAGE_PIXELS", 100)
    with pytest.raises(ValueError, match="studio_image_format_invalid"):
        backend._verified_image_metadata(base64.b64encode(buf.getvalue()).decode(), "image/png")


def test_video_decode_cache_reuses_only_recent_successful_identical_bytes(monkeypatch):
    from mission_control import studio_media_backend as backend

    body = bytes.fromhex("000000106674797069736f6d30303030")
    calls = []
    clock = [100.0]
    monkeypatch.setattr(backend, "_video_proofs", backend.OrderedDict())
    monkeypatch.setattr(backend.time, "monotonic", lambda: clock[0])

    def verify(value):
        calls.append(value)
        if value.endswith(b"bad"):
            raise RuntimeError("decode_failed")

    monkeypatch.setattr(backend, "_verify_video_bytes", verify)
    backend._verify_video_content_once(body)
    backend._verify_video_content_once(body)
    assert calls == [body]
    backend._verify_video_content_once(body + b"changed")
    assert calls == [body, body + b"changed"]
    for _ in range(2):
        with pytest.raises(RuntimeError, match="decode_failed"):
            backend._verify_video_content_once(body + b"bad")
    assert calls.count(body + b"bad") == 2
    clock[0] += backend._VIDEO_PROOF_TTL_SECONDS + 1
    backend._verify_video_content_once(body)
    assert calls.count(body) == 2
    monkeypatch.setattr(backend, "_VIDEO_PROOF_MAX_ENTRIES", 2)
    for i in range(4):
        backend._verify_video_content_once(body + bytes([i]))
    assert len(backend._video_proofs) == 2
    assert all(isinstance(key, str) and len(key) == 64 for key in backend._video_proofs)
    assert all(isinstance(expiry, float) for expiry in backend._video_proofs.values())
