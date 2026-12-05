"""Founder-only SMI Organiser and connectivity-brief review surfaces."""
from __future__ import annotations

from uuid import uuid4

from flask import Blueprint, make_response, redirect, render_template, request, url_for

from . import (
    connectivity_briefs,
    engineering_dispatch,
    engineering_dispatch,
    organiser_schedules,
    public_store,
    smi_archive,
    smi_chat_runtime_core,
    web_security,
    workspaces,
)

bp = Blueprint("smi_organiser", __name__)


def _no_store(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def _owner() -> tuple[str, dict[str, object]]:
    user = web_security.current_authenticated_user()
    if not isinstance(user, dict):
        raise PermissionError("authentication_required")
    return str(user["id"]), user


def _read(owner_id: str):
    schedules = organiser_schedules.list_all(owner_id)
    briefs = connectivity_briefs.list_all(owner_id)
    return schedules, briefs


def _page(*, error: str = "", form: dict[str, object] | None = None, status: int = 200):
    owner_id, _user = _owner()
    schedules: tuple[dict[str, object], ...] = ()
    briefs: tuple[dict[str, object], ...] = ()
    store_error = ""
    try:
        schedules, briefs = _read(owner_id)
    except (
        organiser_schedules.ScheduleMirrorUnavailable,
        connectivity_briefs.ConnectivityBriefUnavailable,
        workspaces.WorkspaceUnavailable,
    ) as exc:
        store_error = str(exc)
    # Reuse the canonical owner-scoped conversation store, not a new archive.
    # Only metadata is projected; a stored chat is not an agent execution receipt.
    conversation_history = {"available": False, "items": []}
    try:
        conversations = smi_chat_runtime_core.list_conversations(owner_id)
        conversation_history = {
            "available": True,
            "items": [
                {key: item[key] for key in ("conversation_id", "title", "updated_at", "message_count")}
                for item in conversations
            ],
        }
    except Exception:  # noqa: BLE001 - a missing store must not imply an empty history.
        conversation_history = {"available": False, "items": []}
    engineering_receipt = {"queue_state": "Unknown", "test_status": "Unknown", "independent_verification": False}
    selected_job = request.args.get("engineering_job", "")
    if selected_job:
        try:
            engineering_receipt = engineering_dispatch.offline_acceptance_status(identity_id=owner_id, job_id=selected_job)
        except Exception:
            pass  # Fail closed: never expose another owner or an unavailable store.
    engineering_status = None
    requested_job = str(request.args.get("engineering_job") or "").strip()
    if requested_job:
        try:
            engineering_status = engineering_dispatch.offline_acceptance_status(
                identity_id=owner_id, job_id=requested_job,
            )
        except Exception:  # noqa: BLE001 - inaccessible jobs must not disclose receipts.
            engineering_status = {"queue_state": "UNKNOWN", "test_status": "Unknown"}
    response = make_response(
        render_template(
            "organiser.html",
            schedules=schedules,
            briefs=briefs,
            archive=smi_archive.status(),
            conversation_history=conversation_history,
            engineering_status=engineering_status,
            engineering_receipt=engineering_receipt,
            error=error or store_error,
            form=form or {},
            imported=request.args.get("imported", ""),
            oap_csrf_token=web_security.csrf_token(),
        ),
        status,
    )
    return _no_store(response)


@bp.get("/organiser")
@web_security.login_required(founder_only=True)
def dashboard():
    return _page()


@bp.post("/organiser/engineering-acceptance")
@web_security.login_required(founder_only=True)
def request_engineering_acceptance():
    """Founder opts in to one bounded local test mission, never source writes."""
    if not web_security.csrf_valid(request):
        return _page(error="csrf_failed", status=403)
    owner_id, _user = _owner()
    if request.form.get("authorise_tests") != "on":
        return _page(error="explicit_test_authorisation_required", status=403)
    tests = str(request.form.get("test_files") or "")
    try:
        job_id = engineering_dispatch.queue_offline_acceptance(
            identity_id=owner_id, test_spec=tests,
        )
    except (PermissionError, ValueError, FileNotFoundError) as exc:
        return _page(error=str(exc), status=400)
    except Exception:  # noqa: BLE001 - do not leak internal DB or path details.
        return _page(error="engineering_queue_unavailable", status=503)
    return redirect(url_for("smi_organiser.dashboard", engineering_job=job_id))


@bp.post("/organiser/connectivity-briefs")
@web_security.login_required(founder_only=True)
def import_connectivity_brief():
    if not web_security.csrf_valid(request):
        return _page(error="csrf_failed", form=dict(request.form), status=403)
    owner_id, user = _owner()
    links = tuple(
        line.strip()
        for line in str(request.form.get("evidence_links") or "").splitlines()
        if line.strip()
    )
    form = dict(request.form)
    try:
        public_store.ensure_authenticated_user(
            owner_id,
            email=str(user.get("email") or ""),
            display_name=str(user.get("name") or "Founder"),
            email_verified=bool(user.get("email_verified")),
            store_email=False,
        )
        brief = connectivity_briefs.ConnectivityBrief(
            brief_id=str(request.form.get("brief_id") or uuid4()),
            source_run_id=str(request.form.get("source_run_id") or ""),
            title=str(request.form.get("title") or ""),
            completed_at=str(request.form.get("completed_at") or ""),
            summary=str(request.form.get("summary") or ""),
            evidence_links=links,
            evidence_score=int(request.form.get("evidence_score") or -1),
            decision=str(request.form.get("decision") or "pending_review"),
            no_material_update=request.form.get("no_material_update") == "on",
        )
        connectivity_briefs.upsert(owner_id, brief)
    except (
        TypeError,
        ValueError,
        PermissionError,
        connectivity_briefs.ConnectivityBriefUnavailable,
        workspaces.WorkspaceUnavailable,
        public_store.PublicStoreUnavailable,
    ) as exc:
        return _page(error=str(exc), form=form, status=400)
    return redirect(url_for("smi_organiser.dashboard", imported=brief.brief_id))


@bp.post("/organiser/engineering/acceptance")
@web_security.login_required(founder_only=True)
def queue_engineering_acceptance():
    """Founder/CSRF-gated submission to the existing local native worker."""
    if not web_security.csrf_valid(request):
        return _page(error="csrf_failed", status=403)
    owner_id, _user = _owner()
    test_spec = str(request.form.get("tests") or "")
    if len(test_spec) > 600:
        return _page(error="engineering_test_scope_too_large", status=400)
    try:
        job_id = engineering_dispatch.queue_offline_acceptance(
            identity_id=owner_id, test_spec=test_spec,
        )
    except (ValueError, PermissionError, OSError) as exc:
        return _page(error=str(exc), status=400)
    except Exception:
        return _page(error="engineering_queue_unavailable", status=503)
    return redirect(url_for("smi_organiser.dashboard", engineering_job=job_id))
