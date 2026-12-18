"""Canonical, read-only anatomy for the OAP Digital Organism.

This module is an architecture registry, not an execution engine. It keeps
approved system boundaries in one place and validates them before they are
rendered. It never reads or writes the database and exposes no mutation
operations.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any

from . import smi_master_spec
from .agents import ADVISORY_AGENT_NAMES as ADVISORY_AGENTS
from .agents import (
    AGENT_ANATOMY,
    INTELLIGENCE_FAMILIES,
    INTELLIGENCE_PROVIDERS,
    validate_agent_registry,
)
from .agents import INTELLIGENCE_WORLD_NAMES as INTELLIGENCE_WORLDS

# Named advisors remain advisory. Region/governance-role assignment is a
# separate governed act and is checked for overlap before activation.
AGENT_ROLE_ASSIGNMENTS: tuple[dict[str, str], ...] = ()

GOVERNANCE_LAW = (
    {"actor": "Intelligence", "action": "proposes"},
    {"actor": "Guardian", "action": "protects"},
    {"actor": "Builder", "action": "creates"},
    {"actor": "Identity", "action": "validates"},
    {
        "actor": "Sovereign",
        "action": "decides",
        "authority": "Human Authority",
    },
    {"actor": "HRM", "action": "remembers"},
    {"actor": "Organism", "action": "grows"},
)

SMI_OUTPUT_STATES = (
    "RECOMMENDATION_READY",
    "REVIEW_REQUIRED",
    "BLOCK_REQUEST",
    "SYSTEM_LOG_ONLY",
)

APPROVED_STATE_PATH = (
    "RECEIVED",
    "IDENTITY_VERIFIED",
    "SMI_REVIEWED",
    "GUARDIAN_PASSED",
    "HUMAN_REVIEW_REQUIRED",
    "HUMAN_APPROVED",
    "KERNEL_EXECUTED",
    "HRM_RECORDED",
)

REJECTED_STATE_PATH = (
    "HUMAN_REJECTED",
    "EXECUTION_BLOCKED",
    "HRM_RECORDED",
)

ORGANISM_SIGNAL_PATH = (
    "OAP CORE",
    "NEXUS",
    "Thalamus",
    "SMI Brain",
    "Judgement",
    "Human Authority",
    "Living Kernel",
    "Body Organ",
    "HRM",
)

SAFE_AUTONOMY_ACTIONS = (
    "observe",
    "self_check",
    "coherence_review",
    "retry_nonconsequential",
    "draft",
    "queue_intent",
    "propose_improvement",
)

BLOCKED_CONSEQUENTIAL_ACTIONS = (
    "approve_recommendation",
    "self_promote",
    "self_apply_improvement",
    "deploy",
    "publish_external",
    "payment_capture",
    "money_transfer",
    "royalty_payout",
    "driver_dispatch",
    "permission_change",
    "role_change",
    "production_migration",
    "parcel_carrier_handoff",
    "physical_post_office_activation",
    "esim_activation",
    "carrier_switch",
    "public_precise_tracking",
)


ORGANISM_SYSTEMS: tuple[dict[str, Any], ...] = (
    {
        "id": "oasis",
        "name": "OASIS",
        "anatomy": "Environment",
        "responsibility": "Hosts the organism's local and global operating habitat.",
        "aliases": (),
    },
    {
        "id": "sp_signals",
        "name": "SP Signals",
        "anatomy": "Senses",
        "responsibility": "Receives observable signals without deciding their outcome.",
        "aliases": (),
    },
    {
        "id": "oap_core",
        "name": "OAP CORE",
        "anatomy": "Connective context tissue",
        "responsibility": (
            "Normalises OAP-owned context and carries it toward NEXUS without "
            "making decisions or gaining execution authority."
        ),
        "aliases": (),
    },
    {
        "id": "nexus",
        "name": "NEXUS",
        "anatomy": "Neck and nervous system",
        "responsibility": "Connects brain and body and carries signals throughout the organism; it is not another brain.",
        "aliases": (),
    },
    {
        "id": "identity",
        "name": "Identity Engine",
        "anatomy": "Identity and DNA validation",
        "responsibility": "Validates the requester and applicable permissions.",
        "aliases": ("Identity",),
    },
    {
        "id": "smi",
        "name": "SMI",
        "anatomy": "Brain",
        "responsibility": "Coordinates intelligence and produces recommendations only.",
        "aliases": ("Sovereign Megaverse Intelligence",),
    },
    {
        "id": "aegis",
        "name": "Aegis",
        "anatomy": "Defensive shield",
        "responsibility": "Performs rapid technical and constitutional safety checks.",
        "aliases": (),
    },
    {
        "id": "guardian",
        "name": "Guardian",
        "anatomy": "Protective gate",
        "responsibility": "Protects the organism and blocks unsafe progression.",
        "aliases": (),
    },
    {
        "id": "war_room",
        "name": "War Room",
        "anatomy": "Strategic simulation chamber",
        "responsibility": "Simulates consequences; it never makes the final decision.",
        "aliases": (),
    },
    {
        "id": "human_authority",
        "name": "Human Authority",
        "anatomy": "Sovereign will",
        "responsibility": "Approves or rejects; it is the only final authority.",
        "aliases": ("Sovereign",),
    },
    {
        "id": "living_kernel",
        "name": "Living Kernel",
        "anatomy": "Heart",
        "responsibility": "Coordinates only actions carrying recorded human approval.",
        "aliases": ("OAP Kernel",),
    },
    {
        "id": "body_systems",
        "name": "Body Systems",
        "anatomy": "Body and execution",
        "responsibility": "Builder creates and bounded systems execute approved work.",
        "aliases": ("Builder", "Execution Systems"),
    },
    {
        "id": "memory",
        "name": "HRM and JOOG MEMORY",
        "anatomy": "Memory",
        "responsibility": "Records context, decisions, outcomes and organism learning.",
        "aliases": ("HRM Core",),
    },
)




CAPABILITY_ANATOMY: tuple[dict[str, Any], ...] = (
    {"id":"continuity_intelligence","name":"Continuity Intelligence","brain_regions":("hippocampus","occipital_lobe","cerebellum"),"body_owner":"OAP Studio / Media","protection_owner":"Guardian + Rights","memory_owner":"HRM / Founder Library","execution_owner":"Studio renderer","status":"partial","missing":"Persistent cross-scene identity, wardrobe, object, camera, lighting and timing lineage across generated scenes.","consequential_execution":False},
    {"id":"workspace_orchestrator","name":"Workspace Orchestrator","brain_regions":("thalamus","frontal_lobe","corpus_callosum"),"body_owner":"Living Kernel / Studio","protection_owner":"Guardian","memory_owner":"HRM","execution_owner":"Living Kernel after approval","status":"ready","missing":"No missing machine-side orchestration function; consequential execution remains separately Human-Authority-gated by design.","consequential_execution":False},
    {"id":"oap_data_builder","name":"OAP Data Builder","brain_regions":("parietal_lobe","frontal_lobe"),"body_owner":"OAP Data","protection_owner":"Skin + Guardian","memory_owner":"HRM audit receipts","execution_owner":"Builder / Living Kernel","status":"partial","missing":"Visual schema relationships, affected-row preview, rollback preview and governed migration execution.","consequential_execution":True},
    {"id":"live_build_preview","name":"Live Build Preview Engine","brain_regions":("frontal_lobe","occipital_lobe","parietal_lobe","cerebellum"),"body_owner":"Builder / Infrastructure","protection_owner":"Guardian + Green Gate","memory_owner":"HRM build receipts","execution_owner":"Isolated preview runtime","status":"ready","missing":"No missing browser-isolated machine-side preview function; production deploy and arbitrary generated backend execution remain separately governed by design.","consequential_execution":False},
    {"id":"rights_provenance","name":"Rights & Provenance Engine","brain_regions":("prefrontal_cortex","hippocampus"),"body_owner":"Identity + OAP Data + Media/Music","protection_owner":"Guardian + Liver & Kidneys","memory_owner":"HRM provenance ledger","execution_owner":"Publish/distribution gates","status":"partial","missing":"One canonical asset-rights graph covering owner, source, licence, territory, expiry, derivatives and proof hash.","consequential_execution":True},
    {"id":"realtime_presence","name":"Realtime Presence Intelligence","brain_regions":("temporal_lobe","occipital_lobe","parietal_lobe","brainstem"),"body_owner":"SP Signals + Link Up / Studio","protection_owner":"Skin + Guardian","memory_owner":"Ephemeral by default; HRM only when approved","execution_owner":"Realtime media runtime","status":"partial","missing":"Certified continuous interruptible audio/video participation with barge-in, turn-taking and bounded live visual understanding.","consequential_execution":False},
    {"id":"generative_music","name":"Generative Music Engine","brain_regions":("temporal_lobe","frontal_lobe","cerebellum"),"body_owner":"OAP Music","protection_owner":"Rights & Provenance + Guardian","memory_owner":"OAP Music catalogue + HRM receipts","execution_owner":"Audio renderer","status":"missing","missing":"Proven prompt-to-audio generation, stems, mix, master and playable owner-scoped artifact pipeline.","consequential_execution":False},
)

PHYSIOLOGY_SYSTEMS: tuple[dict[str, Any], ...] = (
    {
        "id": "dna",
        "name": "OAP DNA",
        "biology": "DNA / genome",
        "technical_owner": "Constitution + canonical memory + locked registries",
        "responsibility": "Defines stable organism identity, laws, vocabulary, authority boundaries and canonical structure.",
        "inputs": ("Founder-approved constitutional change", "canonical memory"),
        "outputs": ("rules", "schemas", "identity constraints", "naming locks"),
        "mutation_rule": "Founder-approved, tested, reversible governance change only.",
        "can_execute": False,
    },
    {
        "id": "genes",
        "name": "OAP Genes",
        "biology": "Genes",
        "technical_owner": "Individual policies, route contracts, schemas and agent passports",
        "responsibility": "Expresses smaller bounded traits from OAP DNA without overriding the constitution.",
        "inputs": ("OAP DNA",),
        "outputs": ("feature contracts", "route rules", "capability constraints"),
        "mutation_rule": "Governed change with validation and rollback.",
        "can_execute": False,
    },
    {
        "id": "blood",
        "name": "OAP Blood",
        "biology": "Blood",
        "technical_owner": "Signals + telemetry + Matrix envelopes + HRM receipt references",
        "responsibility": "Carries truth-labelled state through the organism while minimising secrets and unnecessary private data.",
        "inputs": ("sensor events", "tool results", "runtime state", "approved receipts"),
        "outputs": ("bounded signals", "status", "evidence references"),
        "mutation_rule": "Transport only; blood cannot decide or approve.",
        "can_execute": False,
    },
    {
        "id": "circulation",
        "name": "OAP Circulation",
        "biology": "Circulatory system",
        "technical_owner": "NEXUS + signal routing",
        "responsibility": "Moves bounded signals between brain, organs, memory and interfaces.",
        "inputs": ("OAP Blood",),
        "outputs": ("routed state", "organ feedback", "brain inputs"),
        "mutation_rule": "Routing must preserve source, timestamp, privacy class and destination.",
        "can_execute": False,
    },
    {
        "id": "lungs",
        "name": "OAP Lungs",
        "biology": "Respiratory system",
        "technical_owner": "Connectivity Intelligence + network adapters",
        "responsibility": "Manages online/offline exchange, network reachability and resilient connectivity without granting telecom authority.",
        "inputs": ("network state", "authorised external traffic"),
        "outputs": ("connectivity status", "bounded ingress/egress"),
        "mutation_rule": "External exchange remains policy-gated and privacy-reduced.",
        "can_execute": False,
    },
    {
        "id": "skin",
        "name": "OAP Skin",
        "biology": "Skin / epithelial boundary",
        "technical_owner": "Authentication + CSRF + origin controls + public/private surfaces",
        "responsibility": "Defines what may enter or leave the organism and separates Founder-private from public surfaces.",
        "inputs": ("requests", "sessions", "origins", "permissions"),
        "outputs": ("allow", "block", "challenge", "sanitised response"),
        "mutation_rule": "Fail closed; no private boundary may be relaxed silently.",
        "can_execute": False,
    },
    {
        "id": "digestive",
        "name": "OAP Digestive System",
        "biology": "Digestive system",
        "technical_owner": "Ingestion + parsing + validation pipelines",
        "responsibility": "Breaks incoming files, messages, media and source data into validated usable components.",
        "inputs": ("files", "media", "messages", "source payloads"),
        "outputs": ("parsed content", "validated metadata", "safe structured inputs"),
        "mutation_rule": "Malformed or untrusted payloads are rejected or quarantined.",
        "can_execute": False,
    },
    {
        "id": "liver_kidneys",
        "name": "OAP Liver & Kidneys",
        "biology": "Liver / renal filtering",
        "technical_owner": "Sanitisation + minimisation + deduplication + retention controls",
        "responsibility": "Filters secrets, unsafe payloads, stale data, duplicates and unnecessary personal information.",
        "inputs": ("parsed content", "telemetry", "candidate memory"),
        "outputs": ("minimised state", "quarantine", "safe memory candidates"),
        "mutation_rule": "Filtering cannot remove required audit provenance or fabricate missing evidence.",
        "can_execute": False,
    },
    {
        "id": "metabolism",
        "name": "OAP Metabolism",
        "biology": "Metabolism",
        "technical_owner": "Resource controller + rate limits + model/task budgeting",
        "responsibility": "Balances CPU, memory, storage, bandwidth, model depth, queue pressure and operating cost.",
        "inputs": ("load", "capacity", "task depth", "rate state"),
        "outputs": ("resource budget", "throttle", "defer", "safe continue"),
        "mutation_rule": "Stability outranks speed; overload must not become fake success.",
        "can_execute": False,
    },
    {
        "id": "energy",
        "name": "OAP Energy",
        "biology": "Cellular energy",
        "technical_owner": "Compute + battery + service capacity",
        "responsibility": "Represents available operating capacity required for healthy execution.",
        "inputs": ("compute health", "battery/power", "service health", "capacity"),
        "outputs": ("capacity signal", "degraded mode", "offline recommendation"),
        "mutation_rule": "Capacity state informs decisions but cannot override governance.",
        "can_execute": False,
    },
    {
        "id": "endocrine",
        "name": "OAP Endocrine System",
        "biology": "Hormonal signalling",
        "technical_owner": "Priority + urgency + maintenance + AUTO 3/7/21 mode signals",
        "responsibility": "Broadcasts bounded organism-wide mode and priority signals.",
        "inputs": ("risk", "load", "urgency", "maintenance state"),
        "outputs": ("priority", "depth", "recovery mode", "War Room escalation"),
        "mutation_rule": "Mode signals influence routing only; they never bypass permissions.",
        "can_execute": False,
    },
    {
        "id": "immune",
        "name": "OAP Immune System",
        "biology": "Immune system",
        "technical_owner": "Guardian + Aegis + Green Gate",
        "responsibility": "Detects threats, contains unsafe state and blocks fake-green or unauthorised progression.",
        "inputs": ("risk signals", "auth state", "proof state", "policy state"),
        "outputs": ("pass", "hold", "isolate", "block"),
        "mutation_rule": "Protection may block progression but cannot grant final approval.",
        "can_execute": False,
    },
    {
        "id": "healing",
        "name": "OAP Healing System",
        "biology": "Repair / wound healing",
        "technical_owner": "Rollback + Aegis isolation + recovery + Neo witness",
        "responsibility": "Restores safe known-good state after failure using reversible, audited recovery.",
        "inputs": ("failure", "rollback proof", "health state", "last known good"),
        "outputs": ("isolated fault", "recovered state", "retest request"),
        "mutation_rule": "Recovery cannot rewrite authority, erase audit, or silently promote unproven state.",
        "can_execute": False,
    },
    {
        "id": "muscles",
        "name": "OAP Muscles",
        "biology": "Muscular system",
        "technical_owner": "Workers + bounded tools + approved execution paths",
        "responsibility": "Performs approved work after governance and Human Authority requirements are satisfied.",
        "inputs": ("approved kernel intent",),
        "outputs": ("bounded action result",),
        "mutation_rule": "No consequential movement before approval and Green Gate requirements.",
        "can_execute": True,
    },
    {
        "id": "cells",
        "name": "OAP Cells",
        "biology": "Cells",
        "technical_owner": "Services + endpoints + workers + bounded modules",
        "responsibility": "Provides the smallest operating units with defined lifecycle, ownership and health.",
        "inputs": ("local contract", "signals"),
        "outputs": ("local function result", "health", "telemetry"),
        "mutation_rule": "Every cell must have a bounded purpose and observable failure state.",
        "can_execute": False,
    },
    {
        "id": "growth",
        "name": "OAP Growth",
        "biology": "Growth / adaptation",
        "technical_owner": "Recursive Self-Improvement + HRM + Matrix learning",
        "responsibility": "Turns observed outcomes into bounded improvement proposals and tested learning.",
        "inputs": ("outcomes", "Founder corrections", "receipts", "Matrix learning"),
        "outputs": ("lesson", "proposal", "test candidate"),
        "mutation_rule": "Growth may propose; it cannot self-approve, self-deploy or rewrite DNA.",
        "can_execute": False,
    },
)

ORGANISM_PHYSIOLOGY_FLOW: tuple[str, ...] = (
    "Environment",
    "Senses",
    "Skin",
    "Digestive System",
    "Liver & Kidneys",
    "Blood",
    "NEXUS / Circulation",
    "Thalamus",
    "SMI Brain",
    "Matrix + HRM context",
    "Judgement",
    "Guardian + Green Gate",
    "Human Authority",
    "Living Kernel / Heart",
    "Muscles + Body Organs",
    "Outcome sensors",
    "HRM Memory",
    "Matrix Learning",
    "Growth proposal",
)

PHYSIOLOGY_LAWS: tuple[str, ...] = (
    "DNA defines identity; no subsystem rewrites it autonomously.",
    "Blood carries truth-labelled state, not hidden authority.",
    "NEXUS circulates signals; it does not decide.",
    "SMI interprets; it does not independently execute consequential actions.",
    "The Living Kernel coordinates approved action; it does not originate sovereignty.",
    "Guardian and Green Gate may block but never grant Human Authority.",
    "Muscles act only through bounded approved execution paths.",
    "HRM records outcomes; Matrix learns bounded world-state lessons.",
    "Growth proposes reversible improvements; it cannot self-promote.",
    "Human Authority remains final.",
)



BODY_ORGANS: tuple[dict[str, Any], ...] = (
    {
        "id": "infrastructure",
        "name": "OAP Infrastructure",
        "anatomy": "Skeleton and support",
        "responsibility": "Provides stable runtime, storage, networking and support structure.",
        "safe_autonomy": ("observe", "self_check", "coherence_review", "propose_improvement"),
        "gated_edges": ("deploy", "production_migration", "permission_change"),
        "human_authority_final": True,
    },
    {
        "id": "trust",
        "name": "OAP Trust",
        "anatomy": "Immune and trust system",
        "responsibility": "Detects unsafe conditions, validates trust and protects boundaries.",
        "safe_autonomy": ("observe", "self_check", "coherence_review", "retry_nonconsequential"),
        "gated_edges": ("permission_change", "role_change", "publish_external"),
        "human_authority_final": True,
    },
    {
        "id": "world_spot",
        "name": "OAP World and The Spot",
        "anatomy": "Spatial orientation",
        "responsibility": "Represents postcode-to-universe place state and local awareness.",
        "safe_autonomy": ("observe", "self_check", "coherence_review", "draft"),
        "gated_edges": ("public_precise_tracking", "publish_external"),
        "human_authority_final": True,
    },
    {
        "id": "link_up",
        "name": "Link Up",
        "anatomy": "Voice and social communication",
        "responsibility": "Carries human communication, rooms and consented coordination.",
        "safe_autonomy": ("observe", "self_check", "queue_intent", "draft"),
        "gated_edges": ("publish_external", "permission_change", "public_precise_tracking"),
        "human_authority_final": True,
    },
    {
        "id": "tune_core",
        "name": "OAP Music",
        "anatomy": "Auditory culture and expression",
        "responsibility": "Owns OAP music catalogue, release, playlist, rights and royalty workflow.",
        "safe_autonomy": ("observe", "self_check", "coherence_review", "queue_intent", "draft"),
        "gated_edges": ("publish_external", "royalty_payout", "money_transfer"),
        "human_authority_final": True,
    },
    {
        "id": "commerce_core",
        "name": "OAP Commerce Core",
        "anatomy": "Exchange and metabolism",
        "responsibility": "Owns OAP storefront, order, payment-intent and fulfilment workflow.",
        "safe_autonomy": ("observe", "self_check", "coherence_review", "queue_intent", "draft"),
        "gated_edges": ("payment_capture", "money_transfer", "publish_external"),
        "human_authority_final": True,
    },
    {
        "id": "sika",
        "name": "SIKA",
        "anatomy": "Value circulation",
        "responsibility": "Tracks created value, recognition and governed value movement.",
        "safe_autonomy": ("observe", "self_check", "coherence_review", "draft"),
        "gated_edges": ("payment_capture", "money_transfer", "publish_external"),
        "human_authority_final": True,
    },
    {
        "id": "post_core",
        "name": "OAP Post Core",
        "anatomy": "Logistics and distribution",
        "responsibility": "Owns Post Office service, parcel and access-hub workflow.",
        "safe_autonomy": ("observe", "self_check", "queue_intent", "draft"),
        "gated_edges": ("parcel_carrier_handoff", "physical_post_office_activation", "publish_external"),
        "human_authority_final": True,
    },
    {
        "id": "movement",
        "name": "OAP Movement",
        "anatomy": "Locomotor system",
        "responsibility": "Coordinates routes, bookings, certified matching and consented movement state.",
        "safe_autonomy": ("observe", "self_check", "coherence_review", "queue_intent"),
        "gated_edges": ("driver_dispatch", "esim_activation", "carrier_switch", "public_precise_tracking"),
        "human_authority_final": True,
    },
    {
        "id": "media",
        "name": "OAP Media, TV, Music and Live",
        "anatomy": "Visual and broadcast expression",
        "responsibility": "Creates and organises OAP-owned media and broadcast experiences.",
        "safe_autonomy": ("observe", "self_check", "draft", "queue_intent"),
        "gated_edges": ("publish_external",),
        "human_authority_final": True,
    },
    {
        "id": "youth",
        "name": "OAP Youth",
        "anatomy": "Growth and development",
        "responsibility": "Supports youth-safe learning, activities, guardianship and development.",
        "safe_autonomy": ("observe", "self_check", "coherence_review", "draft"),
        "gated_edges": ("publish_external", "permission_change"),
        "human_authority_final": True,
    },
    {
        "id": "nature",
        "name": "OAP Nature",
        "anatomy": "Environmental interface",
        "responsibility": "Connects the organism to ecological and place-based context.",
        "safe_autonomy": ("observe", "self_check", "coherence_review", "draft"),
        "gated_edges": ("publish_external", "public_precise_tracking"),
        "human_authority_final": True,
    },
    {
        "id": "arena",
        "name": "OAP Arena",
        "anatomy": "Coordination and play",
        "responsibility": "Provides bounded games, challenge and social coordination.",
        "safe_autonomy": ("observe", "self_check", "retry_nonconsequential"),
        "gated_edges": ("publish_external", "permission_change"),
        "human_authority_final": True,
    },
)


SMI_REGIONS: tuple[dict[str, str], ...] = (
    {
        "id": "left_hemisphere",
        "name": "Left hemisphere",
        "responsibility": "Logic, rules, code, mathematics and structured analysis.",
        "connection": "Registry and specialist Intelligence",
        "kind": "internal_region",
    },
    {
        "id": "right_hemisphere",
        "name": "Right hemisphere",
        "responsibility": "Creativity, culture, scenarios and human meaning.",
        "connection": "Synthetic Mind and cultural Intelligence",
        "kind": "internal_region",
    },
    {
        "id": "corpus_callosum",
        "name": "Corpus callosum",
        "responsibility": "Merges logical and creative analysis into one recommendation.",
        "connection": "Both hemispheres",
        "kind": "internal_region",
    },
    {
        "id": "frontal_lobe",
        "name": "Frontal lobe",
        "responsibility": "Planning, strategy, judgement and recommendations.",
        "connection": "War Room",
        "kind": "internal_region",
    },
    {
        "id": "parietal_lobe",
        "name": "Parietal lobe",
        "responsibility": "Postcodes, maps, navigation and spatial organism state.",
        "connection": "OASIS and movement systems",
        "kind": "internal_region",
    },
    {
        "id": "temporal_lobe",
        "name": "Temporal lobe",
        "responsibility": "Language, sound, conversation and contextual recognition.",
        "connection": "LinkUp, Media and HRM retrieval",
        "kind": "internal_region",
    },
    {
        "id": "occipital_lobe",
        "name": "Occipital lobe",
        "responsibility": "Images, video, visual recognition and design interpretation.",
        "connection": "Vision inputs and Media",
        "kind": "internal_region",
    },
    {
        "id": "thalamus",
        "name": "Thalamus",
        "responsibility": "Receives, filters and routes incoming signals.",
        "connection": "OAP CORE, SP Signals and NEXUS",
        "kind": "internal_region",
    },
    {
        "id": "hypothalamus",
        "name": "Hypothalamus",
        "responsibility": "Balances priority, resources, urgency and system needs.",
        "connection": "Infrastructure and performance",
        "kind": "internal_region",
    },
    {
        "id": "hippocampus",
        "name": "Hippocampus",
        "responsibility": "Forms and retrieves contextual memories.",
        "connection": "HRM Core",
        "kind": "internal_region",
    },
    {
        "id": "amygdala",
        "name": "Amygdala",
        "responsibility": "Performs rapid threat and risk detection.",
        "connection": "Aegis and Guardian",
        "kind": "internal_region",
    },
    {
        "id": "cerebellum",
        "name": "Cerebellum",
        "responsibility": "Coordinates accuracy, timing, testing and correction.",
        "connection": "Execution systems",
        "kind": "internal_region",
    },
    {
        "id": "brainstem",
        "name": "Brainstem",
        "responsibility": "Maintains health, continuity and the brain-to-body bridge.",
        "connection": "NEXUS and Living Kernel",
        "kind": "bridge",
    },
    {
        "id": "synthetic_mind",
        "name": "Synthetic Mind",
        "responsibility": "Supports integrated reasoning inside the single SMI brain.",
        "connection": "Right hemisphere and corpus callosum",
        "kind": "internal_organ",
    },
)


BOUNDARY_GUARDS = (
    {
        "components": "SMI / Synthetic Mind",
        "resolution": "Synthetic Mind is an internal SMI organ, never a second brain.",
    },
    {
        "components": "OAP CORE / NEXUS / Thalamus",
        "resolution": "OAP CORE supplies context, NEXUS carries it and Thalamus filters it; none is another brain.",
    },
    {
        "components": "NEXUS / Brainstem",
        "resolution": "NEXUS carries signals; Brainstem is the SMI-to-body bridge.",
    },
    {
        "components": "Living Kernel / OAP Kernel",
        "resolution": "Both names resolve to one canonical heart: Living Kernel.",
    },
    {
        "components": "War Room / Human Authority",
        "resolution": "War Room simulates and reviews; Human Authority decides.",
    },
    {
        "components": "Aegis / Guardian",
        "resolution": "Aegis checks threats; Guardian protects the governance gate.",
    },
    {
        "components": "Body organs / Human Authority",
        "resolution": "Organs may act autonomously only inside safe bounded functions; consequential edges stay human-gated.",
    },
)


PROPOSED_REFINEMENTS = (
    {
        "title": "Activate continuously-running Organism Runtime",
        "description": (
            "Run the existing durable organism worker continuously once an approved "
            "always-on compute target is available."
        ),
        "requires_human_approval": True,
    },
    {
        "title": "Approve named-agent region assignments",
        "description": (
            "Map preserved advisory agents to SMI regions only after checking every "
            "assignment for role overlap."
        ),
        "requires_human_approval": True,
    },
    {
        "title": "Reconcile legacy governance labels",
        "description": (
            "Inventory historical labels and compatibility paths before applying the "
            "canonical Intelligence terminology across active documentation."
        ),
        "requires_human_approval": True,
    },
)


def _normalise(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.casefold())


def _duplicates(values: Iterable[str]) -> list[str]:
    seen: dict[str, str] = {}
    duplicates: set[str] = set()
    for value in values:
        normalised = _normalise(value)
        if normalised in seen:
            duplicates.add(value)
        else:
            seen[normalised] = value
    return sorted(duplicates)


def validate_architecture(
    systems: Iterable[Mapping[str, Any]] = ORGANISM_SYSTEMS,
    regions: Iterable[Mapping[str, str]] = SMI_REGIONS,
    worlds: Iterable[str] = INTELLIGENCE_WORLDS,
    governance: Iterable[Mapping[str, str]] = GOVERNANCE_LAW,
    agent_roles: Iterable[Mapping[str, str]] = AGENT_ROLE_ASSIGNMENTS,
    body_organs: Iterable[Mapping[str, Any]] = BODY_ORGANS,
) -> dict[str, Any]:
    """Validate uniqueness and locked authority boundaries without side effects."""

    system_items = tuple(systems)
    region_items = tuple(regions)
    world_items = tuple(worlds)
    governance_items = tuple(governance)
    agent_role_items = tuple(agent_roles)
    organ_items = tuple(body_organs)
    physiology_items = tuple(PHYSIOLOGY_SYSTEMS)
    errors: list[str] = []

    duplicate_ids = _duplicates(item["id"] for item in system_items)
    if duplicate_ids:
        errors.append("Duplicate system identifiers: " + ", ".join(duplicate_ids))

    system_labels = [item["name"] for item in system_items]
    for item in system_items:
        system_labels.extend(item.get("aliases", ()))
    duplicate_labels = _duplicates(system_labels)
    if duplicate_labels:
        errors.append("Duplicate system names or aliases: " + ", ".join(duplicate_labels))

    duplicate_anatomy_roles = _duplicates(item["anatomy"] for item in system_items)
    if duplicate_anatomy_roles:
        errors.append(
            "Overlapping overall-system anatomy roles: "
            + ", ".join(duplicate_anatomy_roles)
        )

    brains = [item for item in system_items if item["anatomy"] == "Brain"]
    if len(brains) != 1 or brains[0]["id"] != "smi":
        errors.append("SMI must be the one and only brain.")

    final_authorities = [
        item for item in system_items if item["id"] == "human_authority"
    ]
    if (
        len(final_authorities) != 1
        or "only final authority"
        not in final_authorities[0]["responsibility"].casefold()
    ):
        errors.append("Human Authority must remain the only final authority.")

    duplicate_regions = _duplicates(item["id"] for item in region_items)
    duplicate_region_names = _duplicates(item["name"] for item in region_items)
    if duplicate_regions or duplicate_region_names:
        errors.append("SMI region names and identifiers must be unique.")

    region_by_id = {item["id"]: item for item in region_items}
    if region_by_id.get("brainstem", {}).get("kind") != "bridge":
        errors.append("Brainstem must remain a bridge, not a second Kernel.")
    if region_by_id.get("synthetic_mind", {}).get("kind") != "internal_organ":
        errors.append("Synthetic Mind must remain an internal SMI organ.")

    duplicate_physiology_ids = _duplicates(item["id"] for item in physiology_items)
    duplicate_physiology_names = _duplicates(item["name"] for item in physiology_items)
    if duplicate_physiology_ids or duplicate_physiology_names:
        errors.append("Physiology identifiers and names must be unique.")
    if any(item.get("mutation_rule") in {None, ""} for item in physiology_items):
        errors.append("Every physiology system requires an explicit mutation rule.")
    if any(item.get("can_execute") is True for item in physiology_items if item["id"] != "muscles"):
        errors.append("Only the Muscles physiology layer may represent bounded execution.")

    duplicate_organ_ids = _duplicates(item["id"] for item in organ_items)
    duplicate_organ_names = _duplicates(item["name"] for item in organ_items)
    duplicate_organ_anatomy = _duplicates(item["anatomy"] for item in organ_items)
    if duplicate_organ_ids or duplicate_organ_names or duplicate_organ_anatomy:
        errors.append("Body-organ identifiers, names and anatomy roles must be unique.")

    allowed_safe = set(SAFE_AUTONOMY_ACTIONS)
    allowed_blocked = set(BLOCKED_CONSEQUENTIAL_ACTIONS)
    for organ in organ_items:
        safe_actions = set(organ.get("safe_autonomy", ()))
        gated_edges = set(organ.get("gated_edges", ()))
        if not safe_actions or not safe_actions <= allowed_safe:
            errors.append(f"Invalid safe autonomy for body organ: {organ.get('name', 'unknown')}")
        if not gated_edges or not gated_edges <= allowed_blocked:
            errors.append(f"Invalid gated edge for body organ: {organ.get('name', 'unknown')}")
        if organ.get("human_authority_final") is not True:
            errors.append(f"Body organ escaped Human Authority: {organ.get('name', 'unknown')}")

    if len(world_items) != 7 or _duplicates(world_items):
        errors.append("The seven Intelligence worlds must remain unique and complete.")

    duplicate_advisors = _duplicates(ADVISORY_AGENTS)
    duplicate_agent_assignments = _duplicates(
        item["agent"] for item in agent_role_items
    )
    duplicate_agent_roles = _duplicates(item["role"] for item in agent_role_items)
    if duplicate_advisors:
        errors.append("Duplicate advisory agents: " + ", ".join(duplicate_advisors))
    if duplicate_agent_assignments:
        errors.append(
            "Agents assigned to overlapping roles: "
            + ", ".join(duplicate_agent_assignments)
        )
    if duplicate_agent_roles:
        errors.append("Duplicate agent roles: " + ", ".join(duplicate_agent_roles))

    expected_law = (
        ("Intelligence", "proposes"),
        ("Guardian", "protects"),
        ("Builder", "creates"),
        ("Identity", "validates"),
        ("Sovereign", "decides"),
        ("HRM", "remembers"),
        ("Organism", "grows"),
    )
    actual_law = tuple(
        (item.get("actor"), item.get("action")) for item in governance_items
    )
    if actual_law != expected_law:
        errors.append("The locked governance law has changed.")

    sovereign = next(
        (item for item in governance_items if item.get("actor") == "Sovereign"),
        {},
    )
    if sovereign.get("authority") != "Human Authority":
        errors.append("Sovereign decisions must belong to Human Authority.")

    canonical_names = system_labels + [item["name"] for item in region_items]
    canonical_names += [item["name"] for item in organ_items]
    canonical_names += list(world_items) + list(ADVISORY_AGENTS)
    banned_names = [
        name
        for name in canonical_names
        if _normalise(name) == "kaa" or "council" in name.casefold()
    ]
    if banned_names:
        errors.append("Prohibited or legacy names found: " + ", ".join(banned_names))

    anatomy_names = tuple(part["name"] for part in AGENT_ANATOMY)
    if anatomy_names != ("Soul", "Mind", "Body"):
        errors.append("Every agent anatomy must remain Soul, Mind and Body only.")

    agent_validation = validate_agent_registry()
    if not agent_validation["passed"]:
        errors.extend(
            f"Agent registry: {error}" for error in agent_validation["errors"]
        )

    master_validation = smi_master_spec.validate_master_spec(
        {
            "major_systems": len(system_items),
            "brain_regions": len(region_items),
            "physiological_systems": len(physiology_items),
            "body_organs": len(organ_items),
            "intelligence_worlds": len(world_items),
        }
    )
    if not master_validation["passed"]:
        errors.extend(
            f"SMI master specification: {error}"
            for error in master_validation["errors"]
        )

    return {
        "passed": not errors,
        "errors": errors,
        "checks": {
            "canonical_systems": len(system_items),
            "body_organs": len(organ_items),
            "physiology_systems": len(physiology_items),
            "smi_regions": len(region_items),
            "intelligence_worlds": len(world_items),
            "intelligence_families": len(INTELLIGENCE_FAMILIES),
            "duplicate_systems": len(duplicate_ids),
            "duplicate_names": len(duplicate_labels),
            "overlapping_anatomy_roles": len(duplicate_anatomy_roles),
            "duplicate_body_organs": len(duplicate_organ_ids) + len(duplicate_organ_names),
            "duplicate_agent_roles": len(duplicate_agent_roles),
            "registered_agents": agent_validation["checks"]["registered_agents"],
            "locked_agent_count": agent_validation["checks"]["locked_agent_count"],
            "missing_passports": agent_validation["checks"]["missing_passports"],
            "roster_complete": agent_validation["checks"]["roster_complete"],
            "proposed_passports": agent_validation["checks"]["proposed_passports"],
            "registry_ready_for_activation": agent_validation["ready_for_activation"],
            "brain_count": len(brains),
            "final_authority": "Human Authority",
            "master_milestones": master_validation["checks"]["milestones"],
            "master_objectives": master_validation["checks"]["master_objectives"],
            "master_protocols": master_validation["checks"]["protocols"],
            "master_acceptance_verified": master_validation["checks"][
                "independently_accepted"
            ],
        },
    }


# Founder master chart: 21284.png. Reference requirements, not new runtime organs.
# Keep the original labels and distinguish registry correspondence from proof.
MASTER_ANATOMY_REFERENCE = {
    "core_foundations": ("Brain", "Heart", "Body", "Soul / Identity"),
    "living_dimensions": (
        "Mind", "Body", "Soul", "Spirit", "Heart", "Senses", "Conscience",
        "Identity", "Memory", "Will", "Time", "Growth", "Recovery",
    ),
    "outside_anatomy": {
        "Head & Face": ("Scalp", "Skull", "Forehead", "Eyes", "Eyelids", "Ears",
                        "Nose", "Cheeks", "Mouth", "Lips", "Teeth", "Tongue", "Jaw", "Chin"),
        "Neck & Trunk": ("Neck", "Shoulders", "Chest", "Back", "Abdomen", "Waist",
                         "Pelvis", "Hips"),
        "Upper Limbs": ("Arms", "Elbows", "Forearms", "Wrists", "Hands", "Palms",
                        "Fingers", "Thumbs"),
        "Lower Limbs": ("Thighs", "Knees", "Legs", "Ankles", "Feet", "Soles", "Toes"),
        "Outer Covering": ("Skin", "Hair", "Nails"),
    },
    "inside_anatomy": (
        "Brain", "Nervous System", "Cardiovascular", "Respiratory", "Digestive",
        "Urinary", "Endocrine", "Lymphatic / Immune", "Reproductive",
    ),
    "organ_systems": {
        "Nervous": ("Brain", "Spinal Cord", "Peripheral Nerves", "Sensory Nerves",
                    "Motor Nerves", "Autonomic Nerves"),
        "Sensory": ("Eyes", "Ears", "Nose", "Tongue", "Skin", "Balance"),
        "Skeletal": ("Skull", "Spine", "Rib Cage", "Shoulder Girdle", "Pelvis",
                     "Arm / Hand Bones", "Leg / Foot Bones", "Joints", "Cartilage"),
        "Muscular": ("Skeletal Muscles", "Smooth Muscles", "Cardiac Muscle",
                     "Tendons", "Ligaments"),
        "Cardiovascular": ("Heart", "Arteries", "Veins", "Capillaries", "Blood",
                           "Circulation"),
        "Respiratory": ("Nasal Cavity", "Pharynx", "Larynx", "Trachea", "Bronchi",
                        "Lungs", "Diaphragm"),
        "Digestive": ("Mouth", "Saliva", "Teeth", "Tongue", "Oesophagus", "Stomach",
                      "Liver", "Gallbladder", "Pancreas", "Small Intestine",
                      "Large Intestine", "Rectum", "Anus"),
        "Urinary": ("Kidneys", "Ureters", "Bladder", "Urethra"),
        "Endocrine": ("Hypothalamus", "Pituitary", "Pineal", "Thyroid",
                      "Parathyroids", "Adrenals", "Pancreatic Cells",
                      "Reproductive Glands"),
        "Lymphatic / Immune": ("Lymph Nodes", "Lymph Vessels", "Spleen", "Thymus",
                               "Bone Marrow", "Immune Cells", "Defence", "Repair"),
        "Reproductive": ("Male / Female Structures", "Gonads", "Internal Organs",
                         "External Anatomy", "Reproduction (Regulated)"),
        "Integumentary": ("Skin", "Hair", "Nails", "Temperature", "Sensation",
                          "Barrier Defence", "Self-Repair"),
    },
    "brain_anatomy": {
        "Cerebrum & Lobes": ("Left Hemisphere", "Right Hemisphere", "Frontal Lobe",
                             "Parietal Lobe", "Temporal Lobe", "Occipital Lobe",
                             "Limbic Lobe", "Insula"),
        "Surface Landmarks": ("Precentral Gyrus", "Postcentral Gyrus", "Central Sulcus",
                              "Parieto-Occipital Sulcus", "Calcarine Sulcus", "Gyri",
                              "Sulci", "Cerebral Cortex"),
        "Connections": ("Corpus Callosum", "Anterior Commissure", "Posterior Commissure",
                        "Septum Pellucidum", "Fornix", "Interthalamic Adhesion"),
        "Deep Centres": ("Thalamus", "Hypothalamus", "Epithalamus", "Pineal Gland",
                         "Pituitary Gland", "Mammillary Body", "Optic Chiasm",
                         "Choroid Plexus"),
        "Limbic & Memory": ("Hippocampus", "Amygdala", "Caudate Nucleus", "Basal Ganglia",
                            "Cingulate Gyrus", "Parahippocampal Gyrus"),
        "Mid & Lower Brain": ("Midbrain", "Cerebral Aqueduct", "Corpora Quadrigemina",
                              "Pons", "Medulla Oblongata", "Brain Stem",
                              "Reticular Activating Formation"),
        "Coordination": ("Cerebellum", "Arbor Vitae", "Motor Coordination", "Precision",
                         "Balance"),
        "Fluid & Protection": ("Lateral Ventricles", "Third Ventricle", "Fourth Ventricle",
                               "Interventricular Foramen", "Foramen of Luschka",
                               "Central Canal", "Meninges", "Skull", "Vertebrae",
                               "Spinal Cord"),
    },
    "integration": ("Sense", "Process", "Understand", "Decide", "Act", "Grow", "Recover"),
}


# Proposed functional correspondence to existing registries, not new organs.
# Names absent from these maps intentionally remain unresolved.
MASTER_FUNCTIONAL_LINKS = {
    "core_foundations": {
        "Brain": ("smi",), "Heart": ("living_kernel",),
        "Body": ("body_systems",), "Soul / Identity": ("dna", "identity"),
    },
    "living_dimensions": {
        "Mind": ("smi", "synthetic_mind"), "Body": ("body_systems", "muscles"),
        "Soul": ("dna", "identity"), "Spirit": ("energy", "healing"),
        "Heart": ("living_kernel",), "Senses": ("sp_signals", "thalamus"),
        "Conscience": ("guardian", "war_room"), "Identity": ("identity", "dna"),
        "Memory": ("memory", "hippocampus"), "Will": ("human_authority",),
        "Time": ("cerebellum", "brainstem"), "Growth": ("growth",),
        "Recovery": ("healing", "aegis"),
    },
    "inside_anatomy": {
        "Brain": ("smi",), "Nervous System": ("nexus",),
        "Cardiovascular": ("living_kernel", "blood", "circulation"),
        "Respiratory": ("lungs",), "Digestive": ("digestive",),
        "Urinary": ("liver_kidneys",), "Endocrine": ("endocrine",),
        "Lymphatic / Immune": ("immune", "guardian", "aegis"),
        "Reproductive": ("growth", "genes"),
    },
    "organ_systems": {
        "Nervous": ("nexus", "brainstem"), "Sensory": ("sp_signals", "thalamus"),
        "Skeletal": ("dna", "oap_core"), "Muscular": ("muscles", "body_systems"),
        "Cardiovascular": ("living_kernel", "blood", "circulation"),
        "Respiratory": ("lungs",), "Digestive": ("digestive",),
        "Urinary": ("liver_kidneys",), "Endocrine": ("endocrine", "hypothalamus"),
        "Lymphatic / Immune": ("immune", "healing", "guardian"),
        "Reproductive": ("growth", "genes"), "Integumentary": ("skin", "healing"),
    },
    "integration": {
        "Sense": ("sp_signals", "thalamus"), "Process": ("oap_core", "smi"),
        "Understand": ("smi", "synthetic_mind"), "Decide": ("human_authority",),
        "Act": ("living_kernel", "muscles"), "Grow": ("growth", "memory"),
        "Recover": ("healing", "aegis"),
    },
}


def master_functional_links() -> dict[str, Any]:
    """Validate proposed links against existing canonical IDs.

    Section-level links do not cover individual parts, nor prove execution.
    Reproductive links mean governed growth only, never autonomous replication.
    """
    ids = {
        item["id"]
        for registry in (ORGANISM_SYSTEMS, PHYSIOLOGY_SYSTEMS, SMI_REGIONS)
        for item in registry
    }
    sections = {}
    for section, links in MASTER_FUNCTIONAL_LINKS.items():
        sections[section] = {
            label: {
                "targets": targets,
                "registry_resolved": bool(targets) and all(target in ids for target in targets),
                "operational_status": "Unknown",
            }
            for label, targets in links.items()
        }
    return sections


def dynamic_anatomy_alignment() -> dict[str, Any]:
    """Project Founder anatomy alignment onto existing systems; not runtime proof."""
    return {
        "nexus": {
            "system_id": "nexus",
            "placement": "Neck and nervous bridge",
            "brain_connection": "brainstem",
            "internal_perspectives": (
                {"name": "Octopus", "passport": "ANIMAL-OCTOPUS-001", "function": "Multi-system coordination"},
                {"name": "Spider", "passport": "ANIMAL-SPIDER-001", "function": "Dependency and duplicate mapping"},
                {"name": "Queen Bee / Bee Swarm", "passport": None, "function": "Collective coordination; distributed work only when needed"},
            ),
            "new_agents_created": False,
            "execution_granted": False,
        },
        "living_kernel": {"system_id": "living_kernel", "placement": "Heart"},
        "oasis": {"system_id": "oasis", "placement": "Environment"},
        "signal_intelligence_monitor": {
            "targets": ("sp_signals", "thalamus"), "placement": "Sensory evidence observation",
            "mapping_status": "FUNCTIONAL_ALIGNMENT",
        },
        "worldstream": {
            "targets": ("parietal_lobe", "lungs", "sp_signals"),
            "placement": "World awareness and external exchange",
            "mapping_status": "PROPOSED_TARGETS_REQUIRE_VERIFICATION",
        },
        "living_pulse": {
            "targets": ("living_kernel",), "placement": "Core heartbeat",
            "mapping_status": "PROPOSED_TARGETS_REQUIRE_VERIFICATION",
        },
        "dynamic_selection": True,
        "one_brain": True,
        "runtime_verified": False,
        "human_authority_final": True,
    }


def master_anatomy_review() -> dict[str, Any]:
    """Expose chart requirements and exact registered brain-region matches.

    Other chart-to-runtime associations remain unresolved until explicitly
    mapped. Matching a name is architecture evidence, never execution evidence.
    """
    brain_names = {
        re.sub(r"[^a-z0-9]", "", item["name"].casefold()): item["id"]
        for item in SMI_REGIONS
    }
    brain_matches = {}
    brain_gaps = []
    for group, labels in MASTER_ANATOMY_REFERENCE["brain_anatomy"].items():
        for label in labels:
            key = re.sub(r"[^a-z0-9]", "", label.casefold())
            match = brain_names.get(key)
            if match:
                brain_matches[label] = match
            else:
                brain_gaps.append({"group": group, "label": label})
    return {
        "reference": "21284.png",
        "requirements": MASTER_ANATOMY_REFERENCE,
        "brain_registry_matches": brain_matches,
        "brain_mapping_gaps": brain_gaps,
        "functional_links": master_functional_links(),
        "dynamic_anatomy_alignment": dynamic_anatomy_alignment(),
        "other_sections_mapping": "Section links proposed; individual parts require review",
        "operational_status": "Unknown",
        "full_organism_verified": False,
        "execution_granted": False,
        "approval_granted": False,
        "human_authority_final": True,
    }


def get_public_anatomy() -> dict[str, Any]:
    """Return the immutable architecture as a template-ready public projection."""

    validation = validate_architecture()
    existing_counts = {
        "major_systems": len(ORGANISM_SYSTEMS),
        "brain_regions": len(SMI_REGIONS),
        "physiological_systems": len(PHYSIOLOGY_SYSTEMS),
        "body_organs": len(BODY_ORGANS),
        "intelligence_worlds": len(INTELLIGENCE_WORLDS),
    }
    return {
        "systems": ORGANISM_SYSTEMS,
        "body_organs": BODY_ORGANS,
        "capability_anatomy": CAPABILITY_ANATOMY,
        "physiology_systems": PHYSIOLOGY_SYSTEMS,
        "physiology_flow": ORGANISM_PHYSIOLOGY_FLOW,
        "physiology_laws": PHYSIOLOGY_LAWS,
        "organism_signal_path": ORGANISM_SIGNAL_PATH,
        "safe_autonomy_actions": SAFE_AUTONOMY_ACTIONS,
        "blocked_consequential_actions": BLOCKED_CONSEQUENTIAL_ACTIONS,
        "smi_regions": SMI_REGIONS,
        "intelligence_worlds": INTELLIGENCE_WORLDS,
        "intelligence_families": INTELLIGENCE_FAMILIES,
        "intelligence_providers": INTELLIGENCE_PROVIDERS,
        "agent_anatomy": AGENT_ANATOMY,
        "advisory_agents": ADVISORY_AGENTS,
        "governance_law": GOVERNANCE_LAW,
        "smi_output_states": SMI_OUTPUT_STATES,
        "approved_state_path": APPROVED_STATE_PATH,
        "rejected_state_path": REJECTED_STATE_PATH,
        "boundary_guards": BOUNDARY_GUARDS,
        "proposed_refinements": PROPOSED_REFINEMENTS if validation["passed"] else (),
        "smi_master_specification": smi_master_spec.specification(existing_counts),
        "validation": validation,
        "human_authority": {
            "status": "Final approval required",
            "message": "This view cannot execute or approve architecture changes.",
        },
    }
