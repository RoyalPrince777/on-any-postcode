from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WRAPPER = ROOT / "mission_control" / "templates" / "ollama_chat.html"
FINAL = ROOT / "mission_control" / "static" / "smi_chat_final.js"
MEDIA_CONTROLS = ROOT / "mission_control" / "static" / "smi_media_controls.js"
CHARACTER = ROOT / "mission_control" / "static" / "smi_live_character.css"
VIEWS = ROOT / "mission_control" / "views.py"
CORE = ROOT / "mission_control" / "smi_chat_runtime_core.py"
STUDIO = ROOT / "mission_control" / "studio_intelligence.py"
MEDIA = ROOT / "mission_control" / "studio_media_backend.py"
HEALTH = ROOT / "mission_control" / "smi_function_health.py"


def test_control_surface_uses_real_runtime_routes():
    wrapper = WRAPPER.read_text(encoding="utf-8")
    for marker in (
        "buttonProofUrl:",
        "studioGenerateUrl:",
        "studioVideoStatusUrl:",
        "studioVideoContentUrl:",
        "brainUrl:",
        "agentsUrl:",
        "infrastructureUrl:",
        "judgementUrl:",
    ):
        assert marker in wrapper


def test_button_proof_is_post_ack_not_click_only():
    views = VIEWS.read_text(encoding="utf-8")
    final = FINAL.read_text(encoding="utf-8")
    assert '@bp.post("/ui/button-proof")' in views
    assert '"click_only_proof": False' in views
    assert "status_code < 200 or status_code >= 400" in views
    assert "await recordButtonProof(actionId,target,response.status)" in final
    assert "clickOnlyProof:false" in final


def test_missing_intelligence_tools_are_added_to_master_tools():
    final = FINAL.read_text(encoding="utf-8")
    for tool_id in (
        "signals-21",
        "guardian",
        "routes",
        "brain",
        "agents",
        "infrastructure",
        "judgement",
    ):
        assert f'id:"{tool_id}"' in final
    assert "functionHealthSync:true" in final
    assert "Search SMI tools" in final


def test_studio_tools_execute_directly_and_completed_video_is_playable():
    final = FINAL.read_text(encoding="utf-8")
    views = VIEWS.read_text(encoding="utf-8")
    studio = STUDIO.read_text(encoding="utf-8")
    media = MEDIA.read_text(encoding="utf-8")
    for tool in ("imagine", "bring_alive", "scene_builder"):
        assert f'studioTool:"{tool}"' in final
    assert "cfg.studioGenerateUrl" in final
    assert "cfg.studioVideoStatusUrl" in final
    assert "cfg.studioVideoContentUrl" in final
    assert '@bp.get("/studio/video/<video_id>/content")' in views
    assert "def generation_content" in studio
    assert "def video_content" in media
    assert "MAX_VIDEO_BYTES" in media



def test_explicit_founder_video_command_uses_canonical_studio_without_duplicate_factory():
    final = FINAL.read_text(encoding="utf-8")
    assert "function isExplicitFactoryVideoCommand(value)" in final
    assert 'document.addEventListener("submit",event=>' in final
    assert 'event.target?.id!=="chat-form"' in final
    assert "event.stopImmediatePropagation()" in final
    assert 'runStudioTool(sourceImage?"bring_alive":"scene_builder",trigger)' in final
    assert 'form.dataset.oapFactoryPending==="1"' in final
    assert 'trigger.dataset.proofAction="studio-scene-builder"' in final
    assert "cfg.studioGenerateUrl" in final


def test_studio_video_preflight_refuses_missing_renderer_and_avoids_fake_green():
    final = FINAL.read_text(encoding="utf-8")
    assert 'fetch(cfg.studioStatusUrl,{credentials:"same-origin",cache:"no-store"})' in final
    assert 'readiness?.generation_backend_configured!==true' in final
    assert "No generation was submitted." in final
    assert "final MP4 unverified" in final
    assert 'artifact.kind==="video_job"&&!artifact.artifact_proven' in final


def test_auto_depth_is_safe_completion_metadata_and_visible():
    core = CORE.read_text(encoding="utf-8")
    final = FINAL.read_text(encoding="utf-8")
    assert '"resolved_depth": int(brain.get("resolved_depth") or 3)' in core
    assert '"auto_selected": bool(brain.get("auto_selected"))' in core
    assert "AUTO resolved to " in final
    assert "autoDepthVisible:true" in final


def test_control_surface_can_turn_green_only_from_durable_post_ack_proof():
    health = HEALTH.read_text(encoding="utf-8")
    receipts = (ROOT / "mission_control" / "smi_receipt_backend.py").read_text(encoding="utf-8")
    assert '"id": "control-surface-v2"' in health
    assert "latest_durable_button_proof" in health
    assert 'spec["id"] == "control-surface-v2"' in health
    assert '"LIVE PROVEN"' in health
    assert "durable_post_ack_button_proof" in receipts
    assert "runtime_acknowledged" in receipts
    assert "click_only_proof" in receipts


def test_character_has_merry_expressive_style_and_reduced_motion():
    css = CHARACTER.read_text(encoding="utf-8")
    for marker in (
        "smiMerryFloat",
        "smiSparkle",
        "smiBlink",
        "smiListenLean",
        "smiThinkTilt",
        "smiTalkBob",
        "prefers-reduced-motion",
    ):
        assert marker in css


def test_media_controls_route_to_canonical_studio_without_duplicate_engine():
    wrapper = WRAPPER.read_text(encoding="utf-8")
    controls = MEDIA_CONTROLS.read_text(encoding="utf-8")
    final = FINAL.read_text(encoding="utf-8")
    views = VIEWS.read_text(encoding="utf-8")
    studio = STUDIO.read_text(encoding="utf-8")

    assert "smi_media_controls.js" in wrapper
    for marker in (
        'id="create-mode-button"',
        'id="edit-mode-button"',
        'id="refine-mode-button"',
        'id="animate-mode-button"',
        'id="character-lock-button"',
        'button.dataset.studioTool = toolId',
        '"edit_image"',
        '"refine_image"',
        "Use as character reference",
        "OAP_SMI_CHARACTER_LOCK",
        "duplicateStudioEngine: false",
    ):
        assert marker in controls

    assert 'character_lock:Boolean(window.OAP_SMI_CHARACTER_LOCK)' in final
    assert 'character_lock=payload.get("character_lock", False)' in views
    assert '"id": "edit_image"' in studio
    assert '"id": "refine_image"' in studio
    assert "studio_media_backend.edit_image" in studio


def test_studio_playback_measurement_requires_actual_frames_and_visible_playback():
    final = FINAL.read_text(encoding="utf-8")
    assert "Measure playback FPS" in final
    assert "video.getVideoPlaybackQuality()" in final
    assert "after.totalVideoFrames-before.totalVideoFrames" in final
    assert "after.droppedVideoFrames-before.droppedVideoFrames" in final
    assert "video.paused||video.ended||document.hidden" in final
    assert "Insufficient playback evidence." in final
    assert "not a display or render-engine certificate" in final
