"""Public product routes and authenticated Mission Control routes."""

from __future__ import annotations

import base64
import hashlib
import json

from flask import (
    Blueprint,
    Response,
    jsonify,
    make_response,
    redirect,
    render_template,
    request,
    stream_with_context,
    url_for,
)

from . import agents as agent_registry
from . import (
    approval_service,
    authority,
    brain,
    civilization,
    infrastructure,
    judgement,
    master_upgrade_contract,
    matrix_simulation,
    ollama_chat,
    organism,
    postgres_db,
    products,
    public_store,
    smi_android_live_evidence,
    smi_auto,
    smi_chat_runtime,
    smi_chatgpt_connector,
    smi_command_dashboard,
    smi_founder_assets,
    smi_receipt_backend,
    smi_recursive_improvement,
    smi_reply_voice_local,
    smi_workbench,
    status,
    studio_build_preview,
    studio_intelligence,
    studio_project_shell,
    studio_provider_capabilities,
    studio_workspace_orchestrator,
    war_room,
    web_security,
    workspaces,
)

ALLOWED_MODES = ("sovereign", "mission", "approval")
BUTTON_PROOF_TARGETS = {
    "map-intelligence": "/on-any-place",
    "war-room": "/mission/war-room",
    "function-health": "/mission/smi/function-health",
    "green-gate": "/mission/smi/green-gate",
    "hrm": "/mission/smi/brain/receipts",
    "founder-library": "/mission/founder-library",
    "improvement": "/mission/improvement",
    "signals-21": "/mission/smi/coherent-automation",
    "guardian": "/mission/smi/brain/evidence-runner/run?command=guardian_check",
    "routes": "/mission/smi/routes",
    "brain": "/mission/brain",
    "agents": "/mission/agents",
    "infrastructure": "/mission/infrastructure",
    "judgement": "/mission/judgement",
    "studio-imagine": "/mission/studio/generate",
    "studio-edit": "/mission/studio/generate",
    "studio-refine": "/mission/studio/generate",
    "studio-bring-alive": "/mission/studio/generate",
    "studio-scene-builder": "/mission/studio/generate",
    "studio-character-swap": "/mission/studio/character-swap/prepare",
    "studio-orchestrate": "/mission/studio/orchestrate/plan",
    "studio-build-preview": "/mission/studio/build-preview",
    "studio-workspace-research": "/mission/studio/workspace/research",
    "studio-workspace-omni": "/mission/studio/workspace/omni",
    "studio-workspace-music": "/mission/studio/workspace/music",
    "studio-workspace-motion": "/mission/studio/workspace/motion",
    "studio-workspace-fast": "/mission/studio/workspace/fast",
    "studio-workspace-code": "/mission/studio/workspace/code",
    "studio-workspace-data": "/mission/studio/workspace/data",
    "studio-workspace-build": "/mission/studio/workspace/build",
}


WAR_ROOM_RUNTIME_ACTIONS = {
    "status": {
        "label": "War Room status",
        "state": "live",
        "signal": "green",
        "message": "Founder-only War Room status projection returned.",
    },
    "alignment-check": {
        "label": "Alignment Check",
        "state": "certified",
        "signal": "green",
        "message": "Canonical governance flow, placement and upgrade-only rules checked.",
    },
    "aegis-check": {
        "label": "Aegis / Guardian Check",
        "state": "guarded",
        "signal": "green",
        "message": "Privacy, safety, public/private and no-fake-green boundaries checked.",
    },
    "function-health": {
        "label": "Function Health",
        "state": "building",
        "signal": "yellow",
        "message": "Read-only function evidence plus post-ack Button Proof receipts are implemented; signed-in browser certification remains required.",
    },
    "green-gate": {
        "label": "Green Gate",
        "state": "building",
        "signal": "yellow",
        "message": "Evidence states are calculated and Button Proof is post-ack only; full Green remains locked until runtime/device proof and Founder Final.",
    },
    "hrm-receipt": {
        "label": "HRM Receipt Boundary",
        "state": "locked",
        "signal": "yellow",
        "message": "This endpoint proves the receipt boundary without writing a production decision or approval.",
    },
    "fresh-logs": {
        "label": "Fresh Logs",
        "state": "external-proof-required",
        "signal": "yellow",
        "message": "Fresh Render logs must be read by the deployment connector; War Room does not invent log evidence.",
    },
    "export-safe-brief": {
        "label": "Export Safe Brief",
        "state": "ready",
        "signal": "green",
        "message": "Safe public brief generated without secrets, private logs, tokens, ISAC internals or security details.",
    },
}

bp = Blueprint(
    "mission_control",
    __name__,
    template_folder="templates",
    static_folder="static",
    static_url_path="/static",
)


def _no_store(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def _error(code: str, message: str, status_code: int):
    return _no_store(
        make_response(jsonify(error={"code": code, "message": message}), status_code)
    )


def _chat_identity() -> str:
    return web_security.authenticated_identity()


def _chat_rate_allowed(identity_id: str) -> bool:
    return web_security.CHAT_BURST_LIMITER.allow(identity_id)


def _war_room_runtime_result(action_id: str) -> dict[str, object]:
    action = WAR_ROOM_RUNTIME_ACTIONS.get(action_id)
    if action is None:
        raise ValueError("Unsupported War Room action.")
    dashboard = war_room.get_war_room_dashboard()
    validation = dashboard.get("validation", {})
    summary = dashboard.get("summary", {})
    safe_brief = None
    if action_id == "export-safe-brief":
        safe_brief = {
            "title": "OAP War Room Safe Brief",
            "status": "Private War Room evidence reviewed.",
            "public_message": (
                "OAP command evidence has been reviewed. Public routes remain separate "
                "from private controls. Any incomplete capability remains Building or Locked "
                "until proof exists."
            ),
            "excluded": (
                "secrets",
                "tokens",
                "private logs",
                "Founder identifiers",
                "database details",
                "ISAC internals",
                "security-sensitive implementation details",
            ),
        }
    return {
        "action_id": action_id,
        "label": action["label"],
        "state": action["state"],
        "signal": action["signal"],
        "message": action["message"],
        "war_room": {
            "mode": dashboard.get("mode"),
            "validation_passed": bool(validation.get("passed")),
            "rated_areas": int(summary.get("rated_areas") or 0),
            "overall_evidence_score": int(summary.get("overall_evidence_score") or 0),
            "runtime_verified": int(summary.get("runtime_verified") or 0),
            "operationally_certified": int(summary.get("operationally_certified") or 0),
            "controls_enabled": False,
            "can_execute": False,
            "can_approve": False,
        },
        "guardian": {
            "no_fake_green": True,
            "private_by_default": True,
            "consequential_execution": "blocked",
            "human_authority_final": True,
        },
        "green_gate": {
            "route_exists": True,
            "csrf_checked": True,
            "state_truthful": True,
            "execution_granted": False,
        },
        "hrm": {
            "receipt_required_for_consequential_action": True,
            "production_write_performed": False,
            "reason": "War Room Runtime v1 actions are safe proof responses only.",
        },
        "safe_brief": safe_brief,
    }


@bp.get("/")
@bp.get("")
@web_security.login_required()
def mission_workspace():
    """Render the non-operational Mission Control workspace."""

    mode = request.args.get("mode", "sovereign").strip().lower()
    if mode not in ALLOWED_MODES:
        return _no_store(
            make_response(
                jsonify(
                    error={
                        "code": "invalid_mode",
                        "message": "Unsupported Mission Control mode.",
                        "allowed_modes": list(ALLOWED_MODES),
                    }
                ),
                400,
            )
        )

    response = make_response(
        render_template(
            "mission.html",
            active_mode=mode,
            allowed_modes=ALLOWED_MODES,
            gateway=status.get_public_gateway_status(),
        )
    )
    return _no_store(response)


@bp.get("/agents")
@web_security.login_required()
def agent_intelligence():
    """Render the OAP-owned Agent Intelligence directory without actions."""

    requested_family = request.args.get("family", "").strip().lower()
    family_id = requested_family or None
    if family_id is not None and family_id not in agent_registry.LOCKED_FAMILY_IDS:
        return _no_store(
            make_response(
                jsonify(
                    error={
                        "code": "invalid_intelligence_family",
                        "message": "Unsupported OAP Intelligence family.",
                        "allowed_families": list(agent_registry.LOCKED_FAMILY_IDS),
                    }
                ),
                400,
            )
        )

    query = request.args.get("q", "")
    response = make_response(
        render_template(
            "agents.html",
            directory=agent_registry.get_public_agent_directory(family_id, query),
        )
    )
    return _no_store(response)


@bp.get("/smi")
@web_security.login_required(founder_only=True)
def smi_command_dashboard_view():
    """Render one Founder command surface from canonical SMI status sources."""

    return _no_store(
        make_response(
            render_template(
                "smi_command_dashboard.html",
                command=smi_command_dashboard.status(),
            )
        )
    )


@bp.get("/smi/status")
@web_security.login_required(api=True, founder_only=True)
def smi_command_dashboard_status():
    """Return the same read-only Founder command projection as JSON."""

    return _no_store(make_response(jsonify(smi_command_dashboard.status())))


@bp.get("/brain")
@web_security.login_required()
def brain_dashboard():
    """Render SMI implementation readiness without running a signal."""

    response = make_response(
        render_template(
            "brain.html",
            brain=brain.get_public_brain_status(),
        )
    )
    return _no_store(response)


@bp.get("/brain/status")
@web_security.login_required(api=True)
def brain_status():
    """Return a coarse, read-only SMI implementation projection."""

    return _no_store(make_response(jsonify(brain.get_public_brain_status())))


@bp.get("/smi-cc")
@bp.get("/war-room")
@web_security.login_required()
def war_room_dashboard():
    """Render the Founder-only evidence dashboard without changing state."""

    response = make_response(
        render_template(
            "war_room.html",
            war_room=war_room.get_war_room_dashboard(),
        )
    )
    return _no_store(response)


@bp.get("/war-room/status")
@web_security.login_required(api=True)
def war_room_status():
    """Return the same read-only, redacted War Room evidence projection."""

    return _no_store(make_response(jsonify(war_room.get_war_room_dashboard())))


@bp.post("/war-room/divisions/route")
@web_security.login_required(api=True)
def war_room_divisions_route():
    """Founder-session-only advisory selection; no actions or votes executed."""
    if not web_security.csrf_valid(request):
        return _error("csrf_failed", "Refresh the secure session.", 403)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _error("invalid_request", "Expected JSON object.", 400)
    mission = payload.get("mission", "")
    notes = payload.get("notes", "")
    if not isinstance(mission, str) or not isinstance(notes, str) or len(mission) > 2000 or len(notes) > 2000:
        return _error("invalid_mission", "Mission and notes must be text within 2000 characters.", 400)
    try:
        result = smi_auto.route_divisions(payload.get("divisions"), thinking=payload.get("thinking", "AUTO"), mission=mission)
    except ValueError as exc:
        return _error("invalid_selection", str(exc), 400)
    # Founder-supplied text is request-scoped; never log, store or treat it as authorisation.
    return _no_store(make_response(jsonify({**result, "mission": mission.strip(), "notes": notes.strip()})))


@bp.post("/war-room/mouse-training")
@web_security.login_required(api=True)
def war_room_mouse_training():
    """Run a bounded interactive fictional exercise inside Founder War Room."""
    if not web_security.csrf_valid(request):
        return _error("csrf_failed", "Refresh secure session.", 403)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _error("invalid_request", "Expected a JSON object.", 400)
    choice = payload.get("choice")
    if choice is not None and not isinstance(choice, str):
        return _error("invalid_choice", "Invalid response.", 400)
    try:
        result = matrix_simulation.run_mouse_attention_training(
            payload.get("objective"), choice=choice
        )
    except ValueError as exc:
        return _error("invalid_training", str(exc), 400)
    return _no_store(make_response(jsonify(result)))


@bp.get("/war-room/actions")
@web_security.login_required(api=True)
def war_room_actions():
    """Return supported safe War Room Runtime v1 actions."""

    return _no_store(
        make_response(
            jsonify(
                actions=tuple(
                    {
                        "id": action_id,
                        "label": action["label"],
                        "state": action["state"],
                        "signal": action["signal"],
                    }
                    for action_id, action in WAR_ROOM_RUNTIME_ACTIONS.items()
                ),
                can_execute=False,
                can_approve=False,
                csrf_required_for_post=True,
            )
        )
    )


@bp.post("/war-room/actions/<action_id>")
@web_security.login_required(api=True)
def run_war_room_action(action_id: str):
    """Run one safe War Room proof action without consequential execution."""

    if not web_security.csrf_valid(request):
        return _error(
            "csrf_failed",
            "The secure session expired. Refresh the page and try again.",
            403,
        )
    try:
        result = _war_room_runtime_result(action_id)
    except ValueError as exc:
        return _error("invalid_war_room_action", str(exc), 400)
    return _no_store(make_response(jsonify(result)))


def _sync_private_identity() -> tuple[dict[str, object], dict[str, object]]:
    """Ensure the verified Neon UUID has its canonical OAP role binding."""

    user = web_security.current_authenticated_user()
    if user is None:  # pragma: no cover - decorator is the fail-closed gate.
        raise PermissionError("authentication_required")
    public_store.ensure_authenticated_user(
        str(user["id"]),
        email=str(user["email"]),
        display_name=str(user["name"]),
        email_verified=bool(user.get("email_verified")),
        store_email=False,
    )
    with postgres_db.connect(readonly=True) as connection:
        record = authority.authority_record(connection, str(user["id"]))
    return user, record or {"is_human_authority": False, "authority_level": 5}


@bp.get("/judgement")
@web_security.login_required()
def judgement_dashboard():
    """Render the five automated sections and sixth human decision gate."""

    try:
        user, authority_record = _sync_private_identity()
        reviews = judgement.list_reviews(
            None if authority_record["is_human_authority"] else str(user["id"])
        )
    except (public_store.PublicStoreUnavailable, RuntimeError):
        return _error(
            "judgement_unavailable",
            "The governed decision ledger is temporarily unavailable.",
            503,
        )
    response = make_response(
        render_template(
            "judgement.html",
            reviews=reviews,
            authority=authority_record,
            judgement_status=judgement.status(),
            approval_status=approval_service.status(),
        )
    )
    return _no_store(response)


@bp.post("/judgement/<request_id>/decision")
@web_security.login_required(api=True)
def judgement_decision(request_id: str):
    """Record one signed level-zero decision; never execute the recommendation."""

    if not web_security.csrf_valid(request):
        return _error(
            "csrf_failed",
            "The secure session expired. Refresh the page and try again.",
            403,
        )
    try:
        user, _authority_record = _sync_private_identity()
        approval_service.record_decision(
            request_id=request_id,
            identity_id=str(user["id"]),
            decision=request.form.get("decision")
            or (request.get_json(silent=True) or {}).get("decision"),
        )
    except authority.HumanAuthorityRequired:
        return _error(
            "human_authority_required",
            "Only active level-zero Human Authority may record this decision.",
            403,
        )
    except ValueError as exc:
        return _error("invalid_decision", str(exc), 400)
    except (approval_service.ApprovalUnavailable, public_store.PublicStoreUnavailable):
        return _error(
            "approval_unavailable",
            "The signed approval receipt could not be recorded safely.",
            503,
        )
    if request.is_json:
        return _no_store(
            make_response(
                jsonify(
                    status="recorded",
                    request_id=request_id,
                    execution_granted=False,
                )
            )
        )
    return _no_store(make_response(redirect(url_for("mission_control.judgement_dashboard"))))


@bp.get("/ollama")
@web_security.login_required()
def ollama_chat_dashboard():
    """Render the local-provider chat shell without contacting the provider."""

    _chat_identity()
    response = make_response(
        render_template(
            "ollama_chat.html",
            chat=ollama_chat.get_public_ollama_chat(),
        )
    )
    return _no_store(response)


@bp.post("/chat")
@web_security.login_required(api=True)
def smi_chat_message():
    """Process one governed recommendation request and persist it in HRM."""
    if not web_security.csrf_valid(request):
        return _error(
            "csrf_failed",
            "The secure session expired. Refresh the page and try again.",
            403,
        )
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return _error("invalid_request", "A JSON object is required.", 400)
    identity_id = _chat_identity()
    try:
        result = smi_chat_runtime.chat(
            payload.get("message"),
            identity_id,
            payload.get("display_name", "OAP Member"),
            payload.get("conversation_id"),
            payload.get("image_data"),
            payload.get("attachment"),
            code_mode=bool(payload.get("code_mode")),
            thinking_level=str(payload.get("thinking_level") or "auto"),
            studio_mode=bool(payload.get("studio_mode")),
            studio_workspace=str(payload.get("studio_workspace") or "auto"),
        )
        return _no_store(make_response(jsonify(result)))
    except (TypeError, ValueError) as exc:
        if str(exc) == "chat_rate_limit":
            response = _error(
                "rate_limited",
                "Too many SMI requests. Wait one minute and try again.",
                429,
            )
            response.headers["Retry-After"] = "60"
            return response
        return _error("invalid_request", str(exc), 400)
    except PermissionError:
        return _error(
            "permission_denied", "REQUEST_RECOMMENDATION permission required", 403
        )
    except RuntimeError:
        return _error(
            "provider_unavailable",
            "SMI provider is temporarily unavailable.",
            503,
        )


@bp.post("/chat/stream")
@web_security.login_required(api=True)
def smi_chat_stream():
    """Stream genuine provider deltas, then confirm governed persistence."""

    if not web_security.csrf_valid(request):
        return _error(
            "csrf_failed",
            "The secure session expired. Refresh the page and try again.",
            403,
        )
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return _error("invalid_request", "A JSON object is required.", 400)
    identity_id = _chat_identity()

    def generate():
        events = smi_chat_runtime.chat_events(
            payload.get("message"),
            identity_id,
            payload.get("display_name", "OAP Member"),
            payload.get("conversation_id"),
            payload.get("image_data"),
            payload.get("attachment"),
            code_mode=bool(payload.get("code_mode")),
            thinking_level=str(payload.get("thinking_level") or "auto"),
            studio_mode=bool(payload.get("studio_mode")),
            studio_workspace=str(payload.get("studio_workspace") or "auto"),
        )
        try:
            for item in events:
                event_name = str(item.get("type", "message"))
                data = {key: value for key, value in item.items() if key != "type"}
                yield (
                    f"event: {event_name}\n"
                    f"data: {json.dumps(data, ensure_ascii=False, separators=(',', ':'))}\n\n"
                )
        finally:
            close_events = getattr(events, "close", None)
            if callable(close_events):
                close_events()

    response = Response(stream_with_context(generate()), mimetype="text/event-stream")
    response.headers["Cache-Control"] = "no-store, no-transform"
    response.headers["X-Accel-Buffering"] = "no"
    response.headers["Connection"] = "keep-alive"
    return response


@bp.post("/chat/reply-audio")
@web_security.login_required(api=True)
def smi_chat_reply_audio():
    """Return ephemeral PCM and phonemes only for this user's completed SMI reply."""
    if not web_security.csrf_valid(request):
        return _error("csrf_failed", "The secure session expired.", 403)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _error("invalid_request", "A JSON object is required.", 400)
    identity_id = _chat_identity()
    if not _chat_rate_allowed(identity_id):
        return _error("rate_limited", "Voice requests are temporarily limited.", 429)
    try:
        voice = smi_reply_voice_local.render_persisted_reply(
            identity_id,
            payload.get("conversation_id"),
            payload.get("request_id"),
        )
    except smi_reply_voice_local.ReplyVoiceContentUnavailable:
        return _error(
            "reply_voice_capacity_exceeded",
            "This reply is outside the current local voice capacity.",
            422,
        )
    except ValueError:
        return _error("reply_voice_unavailable", "No eligible owned reply was found.", 404)
    except (RuntimeError, OSError):
        return _error("reply_voice_unavailable", "Local reply audio is unavailable.", 503)
    return _no_store(
        make_response(
            jsonify(
                audioBase64=base64.b64encode(voice["audio_wav"]).decode("ascii"),
                mime="audio/wav",
                alignment=voice["alignment"],
                engine=voice["engine"],
                engineBuild=voice["engineBuild"],
                voiceLocale=voice["voiceLocale"],
                phonemeIssuedBySynth=True,
                accurateHumanLipSyncProven=False,
                fullRigProven=False,
            )
        )
    )


@bp.post("/chat/founder-final")
@web_security.login_required(api=True)
def smi_chat_founder_final():
    """Record Founder Final for the latest pending Judgement in this chat."""

    if not web_security.csrf_valid(request):
        return _error(
            "csrf_failed",
            "The secure session expired. Refresh the page and try again.",
            403,
        )
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return _error("invalid_request", "A JSON object is required.", 400)
    try:
        result = smi_chat_runtime.record_founder_final(
            _chat_identity(),
            payload.get("conversation_id"),
            payload.get("decision") or "APPROVED",
        )
    except authority.HumanAuthorityRequired:
        return _error(
            "human_authority_required",
            "Only active level-zero Human Authority may record Founder Final.",
            403,
        )
    except ValueError as exc:
        return _error("invalid_founder_final", str(exc), 400)
    except approval_service.ApprovalUnavailable:
        return _error(
            "approval_unavailable",
            "Founder Final could not be recorded safely.",
            503,
        )
    return _no_store(make_response(jsonify(result)))


@bp.post("/chat/feedback")
@web_security.login_required(api=True)
def smi_chat_feedback():
    """Record response feedback without granting execution authority."""

    if not web_security.csrf_valid(request):
        return _error(
            "csrf_failed",
            "The secure session expired. Refresh the page and try again.",
            403,
        )
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return _error("invalid_request", "A JSON object is required.", 400)
    try:
        result = smi_chat_runtime.record_feedback(
            _chat_identity(),
            payload.get("request_id"),
            payload.get("conversation_id"),
            payload.get("signal"),
        )
    except ValueError as exc:
        return _error("invalid_feedback", str(exc), 400)
    except RuntimeError:
        return _error(
            "feedback_unavailable",
            "Feedback could not be recorded safely.",
            503,
        )
    return _no_store(make_response(jsonify(result)))


@bp.get("/conversations")
@web_security.login_required(api=True)
def smi_conversations():
    """List only the current signed-session identity's SMI conversations."""

    try:
        conversations = smi_chat_runtime.list_conversations(_chat_identity())
        return _no_store(make_response(jsonify(conversations=conversations)))
    except RuntimeError:
        return _error(
            "conversation_store_unavailable",
            "Conversation history is temporarily unavailable.",
            503,
        )


@bp.get("/conversations/<conversation_id>")
@web_security.login_required(api=True)
def smi_conversation(conversation_id: str):
    """Load one owned conversation without exposing another identity's data."""

    try:
        conversation = smi_chat_runtime.get_conversation(
            _chat_identity(), conversation_id
        )
        return _no_store(make_response(jsonify(conversation)))
    except ValueError:
        return _error("invalid_conversation", "Conversation not found.", 404)
    except RuntimeError:
        return _error(
            "conversation_store_unavailable",
            "Conversation history is temporarily unavailable.",
            503,
        )


@bp.delete("/conversations/<conversation_id>")
@web_security.login_required(api=True)
def delete_smi_conversation(conversation_id: str):
    """Delete one owned conversation after an explicit CSRF-protected action."""

    if not web_security.csrf_valid(request):
        return _error(
            "csrf_failed",
            "The secure session expired. Refresh the page and try again.",
            403,
        )
    try:
        result = smi_chat_runtime.delete_conversation(
            _chat_identity(), conversation_id
        )
        return _no_store(make_response(jsonify(result)))
    except ValueError:
        return _error("invalid_conversation", "Conversation not found.", 404)
    except RuntimeError:
        return _error(
            "conversation_store_unavailable",
            "Conversation history is temporarily unavailable.",
            503,
        )


@bp.get("/chat/status")
@web_security.login_required(api=True)
def smi_chat_health():
    """Return detailed intelligence health only to a signed-in member."""
    return _no_store(make_response(jsonify(smi_chat_runtime.health())))


@bp.get("/workbench/status")
@web_security.login_required(api=True)
def smi_workbench_status():
    """Return secret-safe tool and capability readiness to the Founder UI."""

    return _no_store(make_response(jsonify(smi_workbench.get_workbench_status())))


@bp.get("/founder-library")
@web_security.login_required(api=True, founder_only=True)
def smi_founder_library():
    """Return only the signed-in Founder's durable asset metadata."""

    try:
        identity = _chat_identity()
        library = smi_founder_assets.list_assets(identity)
        try:
            jobs = workspaces.list_studio_video_jobs(identity)
            recovery_available = True
        except RuntimeError:
            jobs = []
            recovery_available = False
        return _no_store(make_response(jsonify({
            **library, "video_jobs": jobs, "video_recovery_available": recovery_available,
        })))
    except (ValueError, RuntimeError):
        return _error(
            "founder_library_unavailable",
            "Founder Library is temporarily unavailable.",
            503,
        )


@bp.post("/founder-library/cleanup-expired")
@web_security.login_required(api=True, founder_only=True)
def smi_founder_library_cleanup_expired():
    """Apply the previously selected retention policy to visible owner assets."""
    if not web_security.csrf_valid(request):
        return _error("csrf_failed", "Secure session expired.", 403)
    if request.content_length is None or request.content_length > 8192:
        return _error("vault_cleanup_scope_invalid", "Cleanup scope too large.", 400)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _error("vault_cleanup_scope_invalid", "Select owner assets.", 400)
    try:
        with postgres_db.connect(readonly=True) as connection:
            result = smi_founder_assets.cleanup_expired_originals(
                connection, identity_id=_chat_identity(), asset_ids=payload.get("asset_ids"),
            )
        return _no_store(make_response(jsonify(result)))
    except ValueError:
        return _error("vault_cleanup_scope_invalid", "Invalid cleanup scope.", 400)
    except RuntimeError:
        return _error("vault_cleanup_unavailable", "Private cleanup unavailable.", 503)


@bp.post("/founder-library/import-original")
@web_security.login_required(api=True, founder_only=True)
def smi_founder_library_import_original():
    """Explicitly import actual audio or video bytes into the existing Library."""
    if not web_security.csrf_valid(request):
        return _error("csrf_failed", "Secure session expired.", 403)
    if (request.content_length is None
            or request.content_length > smi_founder_assets.VAULT_MAX_BYTES + 65536):
        return _error("vault_size_invalid", "Original exceeds the upload limit.", 413)
    if request.form.get("consent") != "retain_private_30_days":
        return _error("vault_consent_required", "Explicit private storage consent required.", 400)
    upload = request.files.get("original")
    if upload is None:
        return _error("vault_original_required", "Choose the original file.", 400)
    raw = upload.stream.read(smi_founder_assets.VAULT_MAX_BYTES + 1)
    try:
        identity = _chat_identity()
        # Commit the truthful metadata index before attempting private retention.
        # If saving fails, the index still reports that the original is missing.
        with postgres_db.connect() as connection:
            asset_id = smi_founder_assets.index_private_media_import(
                connection, identity_id=identity,
                conversation_id=request.form.get("conversation_id"),
                raw=raw, mime=upload.mimetype,
            )
            connection.commit()
            result = smi_founder_assets.save_private_original(
                connection, identity_id=identity, asset_id=asset_id, raw=raw, consent=True,
            )
        return _no_store(make_response(jsonify(result)))
    except ValueError:
        return _error("vault_original_invalid", "Original or conversation is not eligible.", 400)
    except RuntimeError:
        return _error("vault_unavailable", "Private media vault unavailable.", 503)


@bp.route("/founder-library/<asset_id>/original", methods=["GET", "POST", "DELETE"])
@web_security.login_required(api=True, founder_only=True)
def smi_founder_library_original(asset_id: str):
    """Explicit, owner-only original storage, retrieval and revocation."""
    if request.method != "GET" and not web_security.csrf_valid(request):
        return _error("csrf_failed", "Secure session expired.", 403)
    try:
        with postgres_db.connect(readonly=True) as connection:
            identity = _chat_identity()
            if request.method == "POST":
                if (request.content_length is None
                        or request.content_length > smi_founder_assets.VAULT_MAX_BYTES + 65536):
                    return _error("vault_size_invalid", "Original exceeds the upload limit.", 413)
                if request.form.get("consent") != "retain_private_30_days":
                    return _error("vault_consent_required", "Explicit private storage consent required.", 400)
                upload = request.files.get("original")
                if upload is None:
                    return _error("vault_original_required", "Choose the original file.", 400)
                raw = upload.stream.read(smi_founder_assets.VAULT_MAX_BYTES + 1)
                result = smi_founder_assets.save_private_original(
                    connection, identity_id=identity, asset_id=asset_id, raw=raw, consent=True,
                )
            elif request.method == "DELETE":
                result = smi_founder_assets.delete_private_original(
                    connection, identity_id=identity, asset_id=asset_id,
                )
            else:
                raw, mime = smi_founder_assets.read_private_original(
                    connection, identity_id=identity, asset_id=asset_id,
                )
                response = Response(raw, mimetype=mime)
                response.headers["Content-Disposition"] = 'attachment; filename="oap-studio-original"'
                response.headers["X-Content-Type-Options"] = "nosniff"
                return _no_store(response)
        return _no_store(make_response(jsonify(result)))
    except ValueError:
        return _error("vault_original_unavailable", "Original unavailable or does not match the indexed asset.", 404)
    except RuntimeError:
        return _error("vault_unavailable", "Private media vault unavailable.", 503)


@bp.post("/ui/interaction-proof")
@web_security.login_required(api=True, founder_only=True)
def smi_interaction_proof():
    """Persist one signed, release-bound surface proof after runtime acknowledgement."""

    if not web_security.csrf_valid(request):
        return _error(
            "csrf_failed",
            "The secure session expired. Refresh the page and try again.",
            403,
        )
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return _error("invalid_request", "A JSON object is required.", 400)

    surface_id = str(payload.get("surface_id") or "").strip()
    runtime_instance_id = str(payload.get("runtime_instance_id") or "").strip()
    interaction_id = str(payload.get("interaction_id") or "").strip()
    try:
        status_code = int(payload.get("status_code") or 0)
    except (TypeError, ValueError):
        status_code = 0

    result = smi_receipt_backend.write_interaction_surface_live_proof(
        surface_id=surface_id,
        runtime_instance_id=runtime_instance_id,
        interaction_id=interaction_id,
        status_code=status_code,
        runtime_acknowledged=payload.get("runtime_acknowledged") is True,
        interaction_completed=payload.get("interaction_completed") is True,
    )
    if not result.get("ok"):
        return _error(
            "interaction_proof_not_recorded",
            "The interaction was not eligible for durable certification.",
            409,
        )
    return _no_store(
        make_response(
            jsonify(
                proven=True,
                surface_id=surface_id,
                chronicle_receipt={
                    "receipt_id": result.get("receipt_id"),
                    "durable": bool(result.get("durable")),
                    "backend": result.get("backend"),
                },
                whole_interaction_green=False,
                human_authority_final=True,
            )
        )
    )


@bp.post("/ui/button-proof")
@web_security.login_required(api=True, founder_only=True)
def smi_button_proof():
    """Chronicle one successful Founder UI control only after runtime acknowledgement."""

    if not web_security.csrf_valid(request):
        return _error(
            "csrf_failed",
            "The secure session expired. Refresh the page and try again.",
            403,
        )
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return _error("invalid_request", "A JSON object is required.", 400)
    action_id = str(payload.get("action_id") or "").strip()
    target = str(payload.get("target") or "").strip()
    expected = BUTTON_PROOF_TARGETS.get(action_id)
    if expected is None or target != expected:
        return _error("invalid_button_proof", "Unsupported SMI control proof.", 400)
    try:
        status_code = int(payload.get("status_code") or 0)
    except (TypeError, ValueError):
        return _error("invalid_button_proof", "Invalid runtime status.", 400)
    if status_code < 200 or status_code >= 400:
        return _error("button_not_proven", "Runtime acknowledgement did not succeed.", 409)
    receipt = smi_receipt_backend.write_receipt(
        "agent_tool_connection_receipt",
        {
            "brain_part": "smi_control_surface",
            "gate": 1,
            "command": "button_runtime_proof",
            "signal": "🟣",
            "guardian": "passed_read_only_runtime_ack",
            "green_gate": "button_acknowledged_not_whole_smi_green",
            "founder_final": "required_for_full_green",
            "safe_payload": {
                "action_id": action_id,
                "target": target,
                "status_code": status_code,
                "runtime_acknowledged": True,
                "click_only_proof": False,
                "execution_authority_expanded": False,
            },
        },
    )
    return _no_store(
        make_response(
            jsonify(
                proven=bool(receipt.get("ok")),
                action_id=action_id,
                target=target,
                chronicle_receipt={
                    "receipt_id": receipt.get("receipt_id"),
                    "durable": bool(receipt.get("durable")),
                    "backend": receipt.get("backend"),
                },
                whole_smi_green=False,
                human_authority_final=True,
            )
        )
    )


@bp.get("/studio/status")
@web_security.login_required(api=True, founder_only=True)
def smi_studio_status():
    """Return the canonical Founder-only OAP Studio Intelligence contract."""

    return _no_store(make_response(jsonify(studio_intelligence.status())))


@bp.get("/studio/providers")
@web_security.login_required(api=True, founder_only=True)
def smi_studio_provider_catalogue():
    """Founder-only research catalogue; no external API request."""
    snapshot = studio_provider_capabilities.status(studio_intelligence.studio_media_backend.status())
    return _no_store(make_response(jsonify(snapshot)))


@bp.post("/studio/providers/preflight")
@web_security.login_required(api=True, founder_only=True)
def smi_studio_provider_preflight():
    """CSRF-protected capability check; never spends or executes."""
    if not web_security.csrf_valid(request):
        return _error("csrf_failed", "The secure session expired. Refresh and retry.", 403)
    payload = request.get_json(silent=True)
    try:
        result = studio_provider_capabilities.preflight(
            payload, studio_intelligence.studio_media_backend.status()
        )
    except (TypeError, ValueError) as exc:
        return _error("studio_provider_preflight_invalid", str(exc), 400)
    return _no_store(make_response(jsonify(result)))


@bp.post("/studio/project-shell/prepare")
@web_security.login_required(api=True, founder_only=True)
def smi_studio_project_shell_prepare():
    """Founder-only scene preflight; no paid renderer or publication call."""

    if not web_security.csrf_valid(request):
        return _error(
            "csrf_failed",
            "The secure session expired. Refresh the page and try again.",
            403,
        )
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _error("invalid_request", "A JSON object is required.", 400)
    try:
        result = studio_project_shell.prepare(
            payload.get("scene_id"),
            ratio=payload.get("aspect_ratio", "16:9"),
            fps_target=payload.get("fps_target", 60),
            reference_attached=payload.get("reference_attached", False),
        )
    except (TypeError, ValueError) as exc:
        return _error("project_shell_invalid", str(exc), 400)
    return _no_store(make_response(jsonify(result)))


@bp.get("/studio/workspace/<workspace_id>")
@web_security.login_required(api=True, founder_only=True)
def smi_studio_workspace_preflight(workspace_id: str):
    """Run one read-only Studio workspace preflight for a real button action."""

    try:
        result = studio_intelligence.workspace_preflight(workspace_id)
    except ValueError as exc:
        return _error("invalid_studio_workspace", str(exc), 400)
    return _no_store(make_response(jsonify(result)))


@bp.get("/studio/threat-posture")
@web_security.login_required(api=True, founder_only=True)
def smi_studio_threat_posture():
    """Return fail-closed Studio threat controls without granting execution."""

    return _no_store(make_response(jsonify(studio_intelligence.threat_posture())))




@bp.post("/studio/build-preview")
@web_security.login_required(api=True, founder_only=True)
def smi_studio_build_preview_create():
    """Create one browser-isolated, owner-scoped Build Preview version."""

    payload = request.get_json(silent=True) or {}
    try:
        result = studio_build_preview.create(
            _chat_identity(),
            files=payload.get("files"),
            prompt=payload.get("prompt", ""),
            stopped=bool(payload.get("stopped")),
        )
    except PermissionError as exc:
        return _error("build_preview_stopped", str(exc), 409)
    except (RuntimeError, ValueError, TypeError) as exc:
        return _error("build_preview_blocked", str(exc), 400)
    return _no_store(make_response(jsonify(result)))


@bp.post("/studio/build-preview/<preview_id>/revise")
@web_security.login_required(api=True, founder_only=True)
def smi_studio_build_preview_revise(preview_id: str):
    """Append a new Build Preview version after an explicit revision."""

    payload = request.get_json(silent=True) or {}
    try:
        result = studio_build_preview.revise(
            _chat_identity(),
            preview_id,
            files=payload.get("files"),
            prompt=payload.get("prompt", ""),
            expected_last_hash=str(payload.get("expected_last_hash") or ""),
            stopped=bool(payload.get("stopped")),
        )
    except PermissionError as exc:
        return _error("build_preview_stopped", str(exc), 409)
    except (RuntimeError, ValueError, TypeError) as exc:
        return _error("build_preview_revision_blocked", str(exc), 409)
    return _no_store(make_response(jsonify(result)))


@bp.get("/studio/build-preview/<preview_id>/inspect")
@web_security.login_required(api=True, founder_only=True)
def smi_studio_build_preview_inspect(preview_id: str):
    """Inspect the latest stored preview bundle without executing server code."""

    try:
        result = studio_build_preview.inspect(_chat_identity(), preview_id)
    except (RuntimeError, ValueError, TypeError) as exc:
        return _error("build_preview_inspect_blocked", str(exc), 404)
    return _no_store(make_response(jsonify(result)))


@bp.get("/studio/build-preview/<preview_id>/content")
@web_security.login_required(founder_only=True)
def smi_studio_build_preview_content(preview_id: str):
    """Serve only a browser-isolated candidate document with network disabled."""

    try:
        document = studio_build_preview.render_document(_chat_identity(), preview_id)
    except (RuntimeError, ValueError, TypeError) as exc:
        return _error("build_preview_content_blocked", str(exc), 404)
    response = make_response(document)
    response.headers["Content-Type"] = "text/html; charset=utf-8"
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = (
        "default-src 'none'; img-src data: blob:; style-src 'unsafe-inline'; "
        "script-src 'unsafe-inline'; font-src data:; connect-src 'none'; "
        "form-action 'none'; frame-ancestors 'self'; base-uri 'none'"
    )
    return response


@bp.post("/studio/orchestrate/plan")
@web_security.login_required(api=True, founder_only=True)
def smi_studio_orchestrate_plan():
    """Build a bounded multi-workspace dependency plan; never execute it."""

    payload = request.get_json(silent=True) or {}
    try:
        result = studio_workspace_orchestrator.plan(payload.get("prompt"))
    except ValueError as exc:
        return _error("invalid_orchestration_request", str(exc), 400)
    return _no_store(make_response(jsonify(result)))


@bp.post("/studio/orchestrate/checkpoint")
@web_security.login_required(api=True, founder_only=True)
def smi_studio_orchestrate_checkpoint():
    """Persist one owner-scoped orchestration checkpoint with audit read-back."""

    payload = request.get_json(silent=True) or {}
    try:
        result = studio_workspace_orchestrator.checkpoint(
            _chat_identity(),
            dict(payload.get("mission") or {}),
            expected_last_hash=str(payload.get("expected_last_hash") or ""),
            stopped=bool(payload.get("stopped")),
        )
    except PermissionError as exc:
        return _error("orchestration_stopped", str(exc), 409)
    except (RuntimeError, ValueError) as exc:
        return _error("orchestration_checkpoint_blocked", str(exc), 409)
    return _no_store(make_response(jsonify(result)))


@bp.get("/studio/orchestrate/<mission_id>")
@web_security.login_required(api=True, founder_only=True)
def smi_studio_orchestrate_resume(mission_id: str):
    """Resume the newest owner-scoped orchestration checkpoint."""

    try:
        result = studio_workspace_orchestrator.resume(_chat_identity(), mission_id)
    except (RuntimeError, ValueError) as exc:
        return _error("orchestration_resume_blocked", str(exc), 404)
    return _no_store(make_response(jsonify(result)))


@bp.get("/studio/orchestrate/<mission_id>/next")
@web_security.login_required(api=True, founder_only=True)
def smi_studio_orchestrate_next(mission_id: str):
    """Return the next dependency-eligible workspace without executing it."""

    try:
        result = studio_workspace_orchestrator.next_handoff(
            _chat_identity(), mission_id
        )
    except (RuntimeError, ValueError) as exc:
        return _error("orchestration_handoff_blocked", str(exc), 409)
    return _no_store(make_response(jsonify(result)))


@bp.post("/smi/android-live-evidence")
@web_security.login_required(api=True, founder_only=True)
def smi_android_live_evidence_receipt():
    """Validate real physical Android observations and write one durable HRM receipt."""

    if not web_security.csrf_valid(request):
        return _error(
            "csrf_failed",
            "The secure session expired. Refresh the page and try again.",
            403,
        )
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _error("invalid_request", "A JSON object is required.", 400)
    result = smi_android_live_evidence.record_physical_android_receipt(
        payload,
        identity_id=_chat_identity(),
    )
    status_code = 200 if result.get("accepted") else 409
    if result.get("reasons") == ["durable_hrm_receipt_unconfirmed"]:
        status_code = 503
    return _no_store(make_response(jsonify(result), status_code))


@bp.post("/studio/character-swap/prepare")
@web_security.login_required(api=True, founder_only=True)
def smi_studio_character_swap_prepare():
    """Founder-only SMI character-swap preflight. Never spends credits."""
    if not web_security.csrf_valid(request):
        return _error("csrf_failed", "The secure session expired. Refresh the page and try again.", 403)
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return _error("invalid_request", "A JSON object is required.", 400)
    try:
        result = studio_intelligence.prepare_character_swap(
            source_video_id=payload.get("source_video_id"),
            character_image_id=payload.get("character_image_id"),
            source_duration_seconds=payload.get("source_duration_seconds"),
            quoted_credits=payload.get("quoted_credits"),
        )
    except ValueError as exc:
        return _error("invalid_studio_request", str(exc), 400)
    except RuntimeError:
        return _error("studio_preparation_unavailable", "Studio preparation is unavailable.", 503)
    if not result.get("receipt_proven"):
        return _error("studio_receipt_unconfirmed", "HRM receipt is not verified.", 503)
    return _no_store(make_response(jsonify(result), 200))


@bp.post("/studio/generate")
@web_security.login_required(api=True, founder_only=True)
def smi_studio_generate():
    """Execute one governed Founder-only Studio generation request."""

    if not web_security.csrf_valid(request):
        return _error(
            "csrf_failed",
            "The secure session expired. Refresh the page and try again.",
            403,
        )
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return _error("invalid_request", "A JSON object is required.", 400)
    try:
        video_request = payload.get("tool_id") in ("scene_builder", "bring_alive")
        if video_request:
            request_id = payload.get("studio_request_id")
            fingerprint = hashlib.sha256(json.dumps(
                {key: payload.get(key) for key in ("tool_id", "prompt", "source_image_data",
                 "character_lock", "video_size", "video_seconds", "conversation_id")},
                sort_keys=True, separators=(",", ":"),
            ).encode()).hexdigest()
            reservation = workspaces.reserve_studio_video(
                _chat_identity(), request_id, fingerprint, payload["tool_id"],
            )
            if not reservation["submit"]:
                if not reservation.get("video_id"):
                    return _error("studio_submission_uncertain",
                                  "Submission outcome unknown. Reconcile before retrying.", 409)
                return _no_store(make_response(jsonify({
                    "artifact": {"kind": "video_job", "id": reservation["video_id"],
                                 "status": "submitted", "artifact_proven": False},
                    "state": "recovered_existing_job", "output_generated": False,
                    "publishing_granted": False, "human_authority_final": True,
                })))
        result = studio_intelligence.execute_generation(
            payload.get("tool_id"),
            prompt=payload.get("prompt", ""),
            source_image_data=payload.get("source_image_data", ""),
            character_lock=payload.get("character_lock", False),
            **({
                key: payload[key]
                for key in ("video_size", "video_seconds")
                if key in payload
            }),
        )
        artifact = result.get("artifact") or {}
        if video_request:
            workspaces.finish_studio_video(
                _chat_identity(), request_id, fingerprint, artifact.get("id"),
            )
        studio_asset = {
            "indexed": False,
            "asset_count": 0,
            "reason": "no_proven_indexable_artifact",
            "raw_content_retained": False,
        }
        conversation_id = str(payload.get("conversation_id") or "").strip()
        studio_request_id = str(payload.get("studio_request_id") or "").strip()
        if (
            artifact.get("artifact_proven")
            and artifact.get("kind") == "image"
            and artifact.get("b64_json")
            and conversation_id
            and studio_request_id
        ):
            with postgres_db.connect() as connection:
                studio_asset = smi_founder_assets.record_studio_image_artifact(
                    connection,
                    identity_id=_chat_identity(),
                    conversation_id=conversation_id,
                    request_id=studio_request_id,
                    b64_json=artifact.get("b64_json"),
                    mime_type=artifact.get("mime_type"),
                )
                connection.commit()
        result["founder_asset"] = studio_asset
        result["owner_scoped_asset_indexing"] = True
    except ValueError as exc:
        return _error("invalid_studio_request", str(exc), 400)
    except RuntimeError:
        return _error(
            "studio_generation_unavailable",
            "Studio generation is temporarily unavailable.",
            503,
        )
    return _no_store(make_response(jsonify(result)))


@bp.get("/studio/video/<video_id>/status")
@web_security.login_required(api=True, founder_only=True)
def smi_studio_video_status(video_id: str):
    """Return one governed Studio video-job proof state."""

    try:
        if not workspaces.owns_studio_video(_chat_identity(), video_id):
            return _error("studio_video_not_found", "Owner-bound video job not found.", 404)
        result = studio_intelligence.generation_status(video_id)
    except ValueError as exc:
        return _error("invalid_studio_video", str(exc), 400)
    except RuntimeError:
        return _error(
            "studio_generation_unavailable",
            "Studio generation status is temporarily unavailable.",
            503,
        )
    return _no_store(make_response(jsonify(result)))


@bp.get("/studio/video/<video_id>/content")
@web_security.login_required(api=True, founder_only=True)
def smi_studio_video_content(video_id: str):
    """Proxy one completed Studio video artifact through the first-party Founder origin."""

    try:
        if not workspaces.owns_studio_video(_chat_identity(), video_id):
            return _error("studio_video_not_found", "Owner-bound video job not found.", 404)
        body, mime_type = studio_intelligence.generation_content(video_id)
    except ValueError as exc:
        return _error("invalid_studio_video", str(exc), 400)
    except RuntimeError:
        return _error(
            "studio_generation_unavailable",
            "Studio video content is temporarily unavailable.",
            503,
        )
    response = Response(body, mimetype=mime_type)
    response.headers["Content-Disposition"] = 'inline; filename="oap-studio-video.mp4"'
    return _no_store(response)


@bp.get("/improvement")
@web_security.login_required()
def smi_recursive_improvement_dashboard():
    """Render one Founder-only, evidence-bound improvement review cycle."""

    response = make_response(
        render_template(
            "smi_recursive_improvement.html",
            contract=smi_recursive_improvement.status(),
            cycle=smi_recursive_improvement.run_cycle(),
        )
    )
    return _no_store(response)


@bp.get("/improvement/status")
@web_security.login_required(api=True)
def smi_recursive_improvement_status():
    """Return one live read-only recursive-improvement evidence cycle."""

    return _no_store(make_response(jsonify(smi_recursive_improvement.run_cycle())))


@bp.get("/infrastructure")
@web_security.login_required()
def infrastructure_dashboard():
    """Render locked Infrastructure awareness without provider operations."""

    response = make_response(
        render_template(
            "mission_control/infrastructure.html",
            infrastructure=infrastructure.get_public_infrastructure(),
            shared_health=status.get_public_gateway_status()["components"],
        )
    )
    return _no_store(response)


@bp.get("/spot")
def spot_dashboard():
    """Keep the former product address as a public compatibility redirect."""

    return _no_store(make_response(redirect(url_for("the_spot_front_door"))))


@bp.get("/spot/<capability_id>")
def spot_capability(capability_id: str):
    """Keep former capability addresses as compatibility redirects."""

    capability_slug = products.get_public_spot_slug(capability_id)
    if capability_slug is None:
        capability_slug = "unavailable"
    return _no_store(
        make_response(
            redirect(
                url_for(
                    "spot_capability_front_door", capability_slug=capability_slug
                )
            )
        )
    )


@bp.get("/the-link")
def the_link_dashboard():
    """Keep the former Link address as a public compatibility redirect."""

    return _no_store(make_response(redirect(url_for("the_link_front_door"))))


@bp.get("/linkup")
def link_dashboard():
    """Keep the former LinkUp address as a public compatibility redirect."""

    return _no_store(make_response(redirect(url_for("linkup_front_door"))))


@bp.get("/organism")
@web_security.login_required()
def organism_anatomy():
    """Render the canonical architecture without exposing operational controls."""

    response = make_response(
        render_template(
            "organism.html",
            anatomy=organism.get_public_anatomy(),
        )
    )
    return _no_store(response)


@bp.get("/status")
@web_security.login_required(api=True)
def mission_status():
    """Return the internal status projection only after sign-in."""

    scope = request.args.get("scope", "public").strip().lower()
    if scope != "public":
        return _no_store(
            make_response(
                jsonify(
                    error={
                        "code": "authentication_required",
                        "message": (
                            "Privileged Mission Control status is unavailable "
                            "until Identity and Permission checks are enabled."
                        ),
                    }
                ),
                403,
            )
        )

    return _no_store(make_response(jsonify(status.get_public_gateway_status())))


@bp.get("/civilization")
@web_security.login_required()
def civilization_system_status():
    """Return the canonical, read-only Living Digital Civilization status."""
    return _no_store(
        make_response(jsonify(civilization.get_civilization_status()), 200)
    )


@bp.get("/smi/connector/status")
@web_security.login_required(api=True, founder_only=True)
def smi_connector_status():
    """Founder-session-only read-only status. Not an external ChatGPT auth path."""
    return _no_store(make_response(jsonify(
        smi_chatgpt_connector.safe_status(
            authorized=True,
            studio_status=studio_intelligence.status(),
        )
    ), 200))



@bp.get("/studio/tda")
@web_security.login_required(founder_only=True)
def smi_tda_preview():
    """Private preview and explicit Founder promotion control on port 5000."""
    from flask import current_app

    from . import studio_tda_preview

    if not master_upgrade_contract.private_origin_allowed(request.environ.get("SERVER_PORT")):
        return _error("private_port_required", "Open the private 5000 route.", 404)
    try:
        version, data = studio_tda_preview.candidate(current_app.instance_path)
        studio_tda_preview.document(data)
    except (OSError, ValueError, AttributeError):
        return _no_store(make_response(render_template(
            "smi_tda_preview.html", version=None, csrf=web_security.csrf_token()
        ), 503))
    return _no_store(make_response(render_template(
        "smi_tda_preview.html", version=version, csrf=web_security.csrf_token()
    )))


@bp.get("/studio/tda/preview/<version>")
@web_security.login_required(founder_only=True)
def smi_tda_preview_content(version):
    from flask import current_app

    from . import studio_tda_preview

    if not master_upgrade_contract.private_origin_allowed(request.environ.get("SERVER_PORT")):
        return _error("private_port_required", "Open the private 5000 route.", 404)
    try:
        actual, data = studio_tda_preview.candidate(current_app.instance_path)
        if version != actual:
            raise ValueError("candidate_version_changed")
        response = make_response(studio_tda_preview.document(data))
    except (OSError, ValueError, AttributeError):
        return _error("candidate_unavailable", "Stage the verified candidate again.", 409)
    response.headers["Content-Security-Policy"] = (
        "sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline' blob:; "
        "style-src 'unsafe-inline'; img-src data: blob:; worker-src blob:; "
        "connect-src 'none'; form-action 'none'; frame-ancestors 'self'; base-uri 'none'"
    )
    return _no_store(response)


@bp.post("/studio/tda/update")
@web_security.login_required(api=True, founder_only=True)
def smi_tda_update():
    """Real preflight, never a simulated public release."""
    from flask import current_app

    from . import studio_tda_preview

    if not master_upgrade_contract.private_origin_allowed(request.environ.get("SERVER_PORT")):
        return _error("private_port_required", "Open the private 5000 route.", 404)
    if not web_security.csrf_valid(request):
        return _error("csrf_failed", "Refresh the private page.", 403)
    try:
        result = studio_tda_preview.publication_preflight(
            current_app.instance_path, request.form.get("version", "")
        )
    except (OSError, ValueError, AttributeError):
        return _error("candidate_changed", "Refresh and inspect the exact build.", 409)
    return _no_store(make_response(render_template(
        "smi_tda_preview.html", version=result["version"],
        csrf=web_security.csrf_token(), result=result
    ), 409))
