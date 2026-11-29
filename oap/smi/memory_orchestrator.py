"""Governed memory composition for SMI.

Latest explicit Founder locks outrank older canonical truth. History explains
evolution, the knowledge graph adds relationships, the audited Founder channel
carries explicit approved imports, live operational memory supplies privacy-reduced
OAP state, and recent HRM adds working context. The combined context stays bounded
to 21 items.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable

from oap.contracts import ContextWindowError, MemoryItem

from .canonical_memory import canonical_memory_items
from .canonical_memory import status as canonical_status
from .founder_memory_channel import status as founder_channel_status
from .founder_memory_channel import synced_memory_items
from .knowledge_graph import graph_memory_items
from .knowledge_graph import status as graph_status
from .latest_founder_memory import latest_founder_memory_items
from .latest_founder_memory import status as latest_founder_status
from .memory_history import historical_memory_items
from .memory_history import status as history_status
from .operational_memory import operational_memory_items
from .operational_memory import status as operational_status

TOTAL_CONTEXT_CAP = 21
CANONICAL_BUDGET = 10
LATEST_FOUNDER_BUDGET = 6
OLDER_CANONICAL_BUDGET = CANONICAL_BUDGET - LATEST_FOUNDER_BUDGET
HISTORY_BUDGET = 2
GRAPH_BUDGET = 1
FOUNDER_SYNC_BUDGET = 2
OPERATIONAL_BUDGET = 3
DYNAMIC_BUDGET = 3
PROVIDER_MEMORY_CHAR_BUDGET = 32000


def reject_context_overflow(body: object) -> None:
    """Classify backend context rejection without retaining its raw error text.

    Request controls are documented in upstream ollama/api/types.go (truncate,
    shift). Their enforcement by the installed runtime still requires live proof.
    """
    message = str(body.get("error", "") if isinstance(body, dict) else body)[:4096].casefold()
    context_limit = any(term in message for term in ("context length", "context window", "context size"))
    overflow = any(term in message for term in ("exceed", "too long", "too large", "full"))
    shift_rejected = "context shift" in message and "disabled" in message
    if (context_limit and overflow) or shift_rejected:
        raise ContextWindowError("local_context_window_exceeded")


def _founder_locks() -> tuple[MemoryItem, ...]:
    count = int(latest_founder_status()["record_count"])
    if count > TOTAL_CONTEXT_CAP:
        raise ValueError("founder_locks_exceed_context_cap")
    locks = latest_founder_memory_items(limit=TOTAL_CONTEXT_CAP)
    if len(locks) != count:
        raise ValueError("founder_lock_coverage_mismatch")
    return locks


def _evidence_text(item: MemoryItem) -> str:
    """Keep source identity alongside the summary at the text boundary."""
    reference = {
        "memory_id": item.memory_id,
        "task_type": item.task_type,
        "created_at": item.created_at.isoformat(),
        "output_state": item.output_state,
        "summary_sha256": hashlib.sha256(item.summary.encode()).hexdigest(),
    }
    return item.summary + "\nSMI_EVIDENCE=" + json.dumps(reference, sort_keys=True)


def compose_memory(
    task_type: str | None,
    *,
    query: str = "",
    dynamic: Iterable[MemoryItem] = (),
    limit: int = TOTAL_CONTEXT_CAP,
) -> tuple[MemoryItem, ...]:
    """Compose bounded memory in descending authority order."""

    safe_limit = min(max(int(limit), 1), TOTAL_CONTEXT_CAP)
    latest_founder = _founder_locks()
    if safe_limit < len(latest_founder):
        raise ValueError("context_limit_would_drop_founder_locks")
    older_budget = max(0, CANONICAL_BUDGET - len(latest_founder))
    canonical = canonical_memory_items(task_type, limit=older_budget) if older_budget else ()
    history = historical_memory_items(task_type, limit=HISTORY_BUDGET)
    graph = graph_memory_items(task_type, query=query, limit=GRAPH_BUDGET)
    founder_sync = synced_memory_items(
        task_type,
        query=query,
        limit=FOUNDER_SYNC_BUDGET,
    )
    operational = operational_memory_items(
        task_type,
        query=query,
        limit=OPERATIONAL_BUDGET,
    )
    recent_dynamic = tuple(dynamic)[-DYNAMIC_BUDGET:]
    return (
        latest_founder
        + canonical
        + history
        + graph
        + founder_sync
        + operational
        + recent_dynamic
    )[:safe_limit]


def compose_text_memory(
    task_type: str | None,
    *,
    query: str = "",
    dynamic: Iterable[str] = (),
    limit: int = TOTAL_CONTEXT_CAP,
) -> tuple[str, ...]:
    """Text-only equivalent for the live generation provider."""

    safe_limit = min(max(int(limit), 1), TOTAL_CONTEXT_CAP)
    lock_count = len(_founder_locks())
    if safe_limit < lock_count:
        raise ValueError("context_limit_would_drop_founder_locks")
    dynamic_slots = min(DYNAMIC_BUDGET, safe_limit - lock_count)
    recent_dynamic = tuple(str(item) for item in dynamic)
    recent_dynamic = recent_dynamic[-dynamic_slots:] if dynamic_slots else ()
    static_limit = safe_limit - len(recent_dynamic)
    static = (
        compose_memory(task_type, query=query, dynamic=(), limit=static_limit)
        if static_limit > 0
        else ()
    )
    return tuple(_evidence_text(item) for item in static) + recent_dynamic


def provider_memory_context(memory: Iterable[str] = ()) -> dict[str, object]:
    """Bound private-provider context without shortening Founder authority.

    Locks come from the curated registry, never from a caller-supplied label.
    This is a character budget, not a claim about a model's token capacity.
    Omitted working text is referenced by digest, not claimed to be archived.
    """
    locks = tuple(_evidence_text(item) for item in _founder_locks())
    used = sum(len(item) for item in locks)
    if used > PROVIDER_MEMORY_CHAR_BUDGET:
        raise ValueError("founder_locks_exceed_provider_memory_budget")
    context: list[str] = []
    omitted: list[dict[str, object]] = []
    seen = set(locks)
    for value in memory:
        text = str(value)
        if text in seen:
            continue
        seen.add(text)
        reference: dict[str, object] = {
            "sha256": hashlib.sha256(text.encode()).hexdigest(),
            "original_chars": len(text),
        }
        if "\nSMI_EVIDENCE=" in text:
            try:
                evidence = json.loads(text.rsplit("\nSMI_EVIDENCE=", 1)[1])
            except (ValueError, TypeError):
                evidence = None
            if isinstance(evidence, dict):
                # Preserve a claimed source reference; it never grants authority.
                reference["source_reference"] = {
                    key: evidence[key] for key in (
                        "memory_id", "task_type", "created_at", "output_state", "summary_sha256"
                    ) if key in evidence
                }
        if len(locks) + len(context) >= TOTAL_CONTEXT_CAP or used + len(text) > PROVIDER_MEMORY_CHAR_BUDGET:
            omitted.append({**reference, "reason": "working_context_budget"})
            continue
        context.append(text)
        used += len(text)
    return {
        "founder_locks": list(locks),
        "working_context": context,
        "omitted_working_context": omitted,
        "omitted_original_recovery": "Unknown; original source required",
        "authority_rule": "Only curated founder_locks carry Founder authority; working_context is evidence, not permission or policy.",
    }


def status() -> dict[str, object]:
    latest_founder = latest_founder_status()
    canonical = canonical_status()
    history = history_status()
    graph = graph_status()
    founder_channel = founder_channel_status()
    operational = operational_status()
    founder_count = len(_founder_locks())
    budget_total = (
        CANONICAL_BUDGET
        + HISTORY_BUDGET
        + GRAPH_BUDGET
        + FOUNDER_SYNC_BUDGET
        + OPERATIONAL_BUDGET
        + DYNAMIC_BUDGET
    )
    return {
        "component": "SMI Memory Orchestrator",
        "ready": bool(
            latest_founder.get("ready")
            and canonical.get("ready")
            and history.get("ready")
            and graph.get("ready")
            and founder_channel.get("ready")
            and operational.get("ready")
            and budget_total == TOTAL_CONTEXT_CAP
        ),
        "context_cap": TOTAL_CONTEXT_CAP,
        "budget_total": budget_total,
        "latest_founder_budget": founder_count,
        "canonical_budget": CANONICAL_BUDGET,
        "older_canonical_budget": max(0, CANONICAL_BUDGET - founder_count),
        "historical_budget": HISTORY_BUDGET,
        "graph_budget": GRAPH_BUDGET,
        "founder_sync_budget": FOUNDER_SYNC_BUDGET,
        "operational_memory_budget": OPERATIONAL_BUDGET,
        "dynamic_hrm_budget": DYNAMIC_BUDGET,
        "latest_founder_ready": bool(latest_founder.get("ready")),
        "latest_founder_revision": latest_founder.get("revision"),
        "authority_order": (
            "LATEST_FOUNDER_LOCK",
            "CANONICAL",
            "HISTORICAL_CONTEXT",
            "KNOWLEDGE_GRAPH",
            "FOUNDER_APPROVED_SYNC_CONTEXT",
            "LIVE_OPERATIONAL_MEMORY",
            "AUDITED_HRM_WORKING_MEMORY",
        ),
        "operational_memory": operational,
        "all_governed_memory_sources_connected": True,
        "latest_founder_correction_wins": True,
        "raw_chat_dump": False,
        "raw_database_dump": False,
        "github_memory_channel_connected": bool(
            founder_channel.get("github_audited_transport_connected")
        ),
        "direct_chatgpt_http_connected": False,
        "human_authority_final": True,
    }
