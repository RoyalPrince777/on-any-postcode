"""Focused fail-closed tests for OAP-owned local media composition."""
from pathlib import Path

import pytest

from mission_control import studio_local_media as render


@pytest.fixture(autouse=True)
def configure_private_root(tmp_path, monkeypatch):
    monkeypatch.setenv("OAP_STUDIO_PRIVATE_ASSET_ROOT", str(tmp_path.parent))


def test_duration_and_filename_guards(tmp_path):
    (tmp_path / "scene.png").write_bytes(b"image")
    with pytest.raises(ValueError, match="duration"):
        render.render_still_video(owner_directory=str(tmp_path), image_name="scene.png",
                                  output_name="clip.mp4", seconds=31)
    with pytest.raises(ValueError, match="filename"):
        render.render_still_video(owner_directory=str(tmp_path), image_name="../scene.png",
                                  output_name="clip.mp4")
    with pytest.raises(ValueError, match="filename"):
        render.render_still_video(owner_directory=str(tmp_path), image_name="scene.png",
                                  output_name="../clip.mp4")


def test_unavailable_renderer_fails_closed(tmp_path, monkeypatch):
    (tmp_path / "scene.png").write_bytes(b"image")
    monkeypatch.setattr(render.shutil, "which", lambda _: None)
    with pytest.raises(render.StudioRenderUnavailable, match="ffmpeg_unavailable"):
        render.render_still_video(owner_directory=str(tmp_path), image_name="scene.png",
                                  output_name="clip.mp4")
    assert not (tmp_path / "clip.mp4").exists()


def test_rejects_existing_output_and_symlink(tmp_path):
    (tmp_path / "scene.png").write_bytes(b"image")
    (tmp_path / "clip.mp4").write_bytes(b"existing")
    with pytest.raises(ValueError, match="already_exists"):
        render.render_still_video(owner_directory=str(tmp_path), image_name="scene.png",
                                  output_name="clip.mp4")
    (tmp_path / "link.png").symlink_to(tmp_path / "scene.png")
    with pytest.raises(ValueError, match="missing_or_unsupported"):
        render.render_still_video(owner_directory=str(tmp_path), image_name="link.png",
                                  output_name="fresh.mp4")


def test_render_produces_verified_mp4_without_publishing(tmp_path, monkeypatch):
    (tmp_path / "scene.png").write_bytes(b"image")
    class Result:
        returncode = 0
        stderr = ""
        stdout = '{"streams":[{"codec_type":"video","width":720,"height":1280,"nb_read_frames":"96"}],"format":{"duration":"4.0"}}'
    def fake_run(args, **_kwargs):
        if args[0].endswith("ffprobe"):
            return Result()
        assert args[1:5] == ["-nostdin", "-hide_banner", "-loglevel", "error"]
        assert "-loop" not in args and "-pix_fmt" in args
        assert "loop=loop=-1:size=1:start=0" in args[args.index("-vf") + 1]
        Path(args[-1]).write_bytes(b"\x00\x00\x00\x18ftypisom" + b"test" * 32)
        return Result()
    monkeypatch.setattr(render.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(render.subprocess, "run", fake_run)
    result = render.render_still_video(owner_directory=str(tmp_path),
                                      image_name="scene.png", output_name="scene.mp4")
    assert result["rendered"] is True
    assert result["published"] is False
    assert len(result["sha256"]) == 64
    assert (tmp_path / "scene.mp4").is_file()
    assert not list(tmp_path.glob(".*.mp4"))

def test_invalid_mp4_probe_never_creates_published_artifact(tmp_path, monkeypatch):
    (tmp_path / "scene.png").write_bytes(b"image")

    class BadResult:
        returncode = 0
        stderr = ""
        stdout = '{"streams":[],"format":{"duration":"4.0"}}'

    def fake_run(args, **_kwargs):
        if args[0].endswith("ffprobe"):
            return BadResult()
        Path(args[-1]).write_bytes(b"\x00\x00\x00\x18ftypisom" + b"test" * 32)
        return BadResult()

    monkeypatch.setattr(render.shutil, "which", lambda name: "/usr/bin/" + name)
    monkeypatch.setattr(render.subprocess, "run", fake_run)
    with pytest.raises(render.StudioRenderUnavailable, match="probe_invalid"):
        render.render_still_video(
            owner_directory=str(tmp_path), image_name="scene.png", output_name="scene.mp4",
        )
    assert not (tmp_path / "scene.mp4").exists()
    assert not list(tmp_path.glob(".*.mp4"))


def test_private_root_required(tmp_path, monkeypatch):
    (tmp_path / "scene.png").write_bytes(b"image")
    monkeypatch.delenv("OAP_STUDIO_PRIVATE_ASSET_ROOT")
    with pytest.raises(render.StudioRenderUnavailable, match="private_asset_root_unconfigured"):
        render.render_still_video(
            owner_directory=str(tmp_path), image_name="scene.png",
            output_name="scene.mp4",
        )


def test_outside_owner_folder_and_symlink_rejected(tmp_path):
    (tmp_path / "scene.png").write_bytes(b"image")
    with pytest.raises(ValueError, match="owner_directory_invalid"):
        render.render_still_video(
            owner_directory=str(tmp_path.parent), image_name="scene.png",
            output_name="scene.mp4",
        )
    linked = tmp_path.parent / (tmp_path.name + "-linked")
    linked.symlink_to(tmp_path, target_is_directory=True)
    try:
        with pytest.raises(ValueError, match="owner_directory_invalid"):
            render.render_still_video(
                owner_directory=str(linked), image_name="scene.png",
                output_name="scene.mp4",
            )
    finally:
        linked.unlink(missing_ok=True)


def test_gif_export_requires_private_root(tmp_path, monkeypatch):
    (tmp_path / "scene.gif").write_bytes(b"GIF89a")
    monkeypatch.delenv("OAP_STUDIO_PRIVATE_ASSET_ROOT", raising=False)
    with pytest.raises(render.StudioRenderUnavailable, match="private_asset_root_unconfigured"):
        render.export_owned_gif_as_mp4(
            owner_directory=str(tmp_path), gif_name="scene.gif", output_name="scene.mp4",
        )


def test_gif_export_rejects_unowned_input_and_existing_output(tmp_path):
    (tmp_path / "scene.gif").write_bytes(b"GIF89a")
    (tmp_path / "scene.mp4").write_bytes(b"existing")
    with pytest.raises(ValueError, match="output_already_exists"):
        render.export_owned_gif_as_mp4(
            owner_directory=str(tmp_path), gif_name="scene.gif", output_name="scene.mp4",
        )
    with pytest.raises(ValueError, match="asset_filename_invalid"):
        render.export_owned_gif_as_mp4(
            owner_directory=str(tmp_path), gif_name="../scene.gif", output_name="fresh.mp4",
        )


def test_gif_export_fails_closed_on_invalid_probe(tmp_path, monkeypatch):
    (tmp_path / "scene.gif").write_bytes(b"GIF89a")
    monkeypatch.setattr(render.shutil, "which", lambda name: "/usr/bin/" + name)

    class Result:
        returncode = 0
        stdout = '{"streams":[],"format":{"duration":"0.84"}}'

    monkeypatch.setattr(render.subprocess, "run", lambda *_args, **_kwargs: Result())
    with pytest.raises(render.StudioRenderUnavailable, match="gif_probe_invalid"):
        render.export_owned_gif_as_mp4(
            owner_directory=str(tmp_path), gif_name="scene.gif", output_name="scene.mp4",
        )
    assert not (tmp_path / "scene.mp4").exists()


def test_gif_export_is_an_export_not_an_ai_generation(tmp_path, monkeypatch):
    (tmp_path / "scene.gif").write_bytes(b"GIF89a" + b"test" * 64)
    monkeypatch.setattr(render.shutil, "which", lambda name: "/usr/bin/" + name)

    class Probe:
        returncode = 0
        stderr = ""
        stdout = '{"streams":[{"codec_type":"video","width":676,"height":376,"nb_read_frames":"21"}],"format":{"duration":"0.84"}}'

    def run(args, **_kwargs):
        if args[0].endswith("ffprobe"):
            return Probe()
        Path(args[-1]).write_bytes(b"fake mp4 fixture")
        return Probe()

    monkeypatch.setattr(render.subprocess, "run", run)
    result = render.export_owned_gif_as_mp4(
        owner_directory=str(tmp_path), gif_name="scene.gif", output_name="scene.mp4",
    )
    assert result["rendered"] is True
    assert result["ai_generated_in_smi"] is False
    assert result["published"] is False
    assert result["payment_authorised"] is False
    assert result["kind"] == "existing_gif_export"
    assert result["source_sha256"] and result["sha256"]
    assert (tmp_path / "scene.mp4").exists()

def test_real_odd_size_still_export_measures_decoded_frames(tmp_path):
    import shutil

    from PIL import Image

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("Local video tools unavailable")
    Image.new("RGB", (321, 241), "gold").save(tmp_path / "scene.png")
    result = render.render_still_video(
        owner_directory=str(tmp_path), image_name="scene.png",
        output_name="scene.mp4", seconds=1,
    )
    assert result["decoded_frames"] == 24
    assert result["output_fps"] == 24
    assert result["measured_encode_fps"] > 0
    assert result["encode_seconds"] > 0
    assert result["render_engine_700_fps_proven"] is False
    assert result["published"] is False

def test_single_decode_still_export_with_audio(tmp_path):
    import shutil
    import subprocess

    from PIL import Image

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("Local video tools unavailable")
    Image.new("RGB", (320, 240), "gold").save(tmp_path / "scene.png")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
         "sine=frequency=440:duration=0.25", str(tmp_path / "sound.wav")],
        check=True, capture_output=True, timeout=15,
    )
    result = render.render_still_video(
        owner_directory=str(tmp_path), image_name="scene.png",
        output_name="scene.mp4", seconds=1, audio_name="sound.wav",
    )
    assert result["decoded_frames"] == 24
    assert result["published"] is False
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0",
         "-show_entries", "stream=codec_name", "-of", "csv=p=0",
         str(tmp_path / "scene.mp4")],
        check=True, capture_output=True, text=True, timeout=15,
    )
    assert probe.stdout.strip() == "aac"
