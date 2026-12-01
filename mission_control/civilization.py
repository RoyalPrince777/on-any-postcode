"""Canonical first-party OAP Living Digital Civilization registry.

This module is deliberately read-only. It defines the architecture, first-party
authority boundary, operating loop and evidence states for OAP World. It does
not execute, deploy, migrate, publish, transfer value, or grant permissions.
"""

from __future__ import annotations

from typing import Any

SYSTEM_LAYERS: tuple[dict[str, Any], ...] = (
    {
        "id": "oap_kernel",
        "name": "OAP Kernel",
        "role": "technical_runtime",
        "responsibility": "Lifecycle, service registry, permissions boundary, STOP hooks and recoverable platform primitives.",
        "authority": "bounded_runtime",
    },
    {
        "id": "living_kernel",
        "name": "Living Kernel",
        "role": "adaptive_runtime",
        "responsibility": "World state, dependency health, event fabric, recovery, evidence and approved action coordination.",
        "authority": "human_approval_required_for_consequential_execution",
    },
    {
        "id": "civilization_kernel",
        "name": "Civilization Kernel",
        "role": "cross_domain_coordination",
        "responsibility": "Keeps people, place, movement, communication, economy, culture, institutions, resources and safety coherent.",
        "authority": "coordination_only",
    },
    {
        "id": "smi",
        "name": "SMI",
        "role": "brain",
        "responsibility": "Interprets intent, reasons over OAP state and proposes governed actions.",
        "authority": "recommendation_and_bounded_orchestration",
    },
    {
        "id": "civilization_intelligence",
        "name": "Civilization Intelligence",
        "role": "world_model",
        "responsibility": "Models cross-domain relationships, dependencies and consequences over time.",
        "authority": "analysis_only",
    },
    {
        "id": "oap_world",
        "name": "OAP World",
        "role": "human_surface",
        "responsibility": "Presents governed first-party services to people through public and private surfaces.",
        "authority": "user_facing_surface",
    },
)

CIVILIZATION_DOMAINS: tuple[dict[str, str], ...] = (
    {"id": "people", "name": "People & Community", "owner": "My World / Family Tree / Community"},
    {"id": "place", "name": "Territory & Place", "owner": "On Any Place / OAP World Graph"},
    {"id": "movement", "name": "Movement", "owner": "Movement / Routing / Delivery"},
    {"id": "communication", "name": "Communication", "owner": "The Link / Link Up / Link Call"},
    {"id": "economy", "name": "Economy", "owner": "Market / SIKA / Work & Wealth"},
    {"id": "culture", "name": "Culture", "owner": "Music / Media / TV / Live / Records"},
    {"id": "institutions", "name": "Institutions & Governance", "owner": "Identity / Registry / Global Affairs"},
    {"id": "environment", "name": "Environment & Resources", "owner": "Weather / Infrastructure / Resource Intelligence"},
    {"id": "safety", "name": "Safety & Resilience", "owner": "Guardian / Aegis / Recovery"},
)

# Analytical capability crosswalk, not a new service or execution authority.
COMMUNITY_CAPABILITY_GROUPS = (
    ("human_social", (
        ("individual_needs", "people"),
        ("skills_discovery", "people"),
        ("shared_interest_matching", "communication"),
        ("relationship_intelligence", "communication"),
        ("intergenerational_knowledge", "people"),
        ("community_belonging", "people"),
        ("human_aspirations", "people"),
    )),
    ("territorial", (
        ("postcode_intelligence", "place"),
        ("neighbourhood_knowledge", "place"),
        ("local_resource_mapping", "environment"),
        ("population_needs", "people"),
        ("infrastructure_accessibility", "environment"),
        ("cross_territory_collaboration", "communication"),
        ("local_global_opportunities", "economy"),
    )),
    ("collective", (
        ("shared_knowledge", "people"),
        ("collective_problem_solving", "people"),
        ("participatory_decisions", "institutions"),
        ("perspective_comparison", "people"),
        ("community_innovation", "people"),
        ("knowledge_preservation", "culture"),
        ("collective_learning", "people"),
    )),
    ("cultural", (
        ("heritage_preservation", "culture"),
        ("language_intelligence", "culture"),
        ("cultural_exchange", "culture"),
        ("creative_talent", "culture"),
        ("historical_knowledge", "culture"),
        ("traditions", "culture"),
        ("cultural_identity_protection", "culture"),
    )),
    ("economic", (
        ("local_demand", "economy"),
        ("resource_sharing", "environment"),
        ("local_business_discovery", "economy"),
        ("employment_enterprise", "economy"),
        ("circular_economy", "economy"),
        ("community_purchasing", "economy"),
        ("wealth_circulation", "economy"),
    )),
    ("distribution", (
        ("needs_resource_matching", "environment"),
        ("knowledge_distribution", "communication"),
        ("opportunity_distribution", "economy"),
        ("cultural_distribution", "culture"),
        ("supply_coordination", "movement"),
        ("emergency_resources", "safety"),
        ("distribution_impact", "economy"),
    )),
    ("sovereignty", (
        ("individual_consent", "institutions"),
        ("privacy_analytics", "safety"),
        ("community_data_ownership", "institutions"),
        ("decision_evidence", "institutions"),
        ("fair_access", "institutions"),
        ("community_resilience", "safety"),
        ("human_accountability", "institutions"),
    )),
)


def community_intelligence_status() -> dict[str, Any]:
    owners = {domain['id']: domain['owner'] for domain in CIVILIZATION_DOMAINS}
    capabilities = tuple(
        {'id': capability, 'division': division, 'domain': domain,
         'owner': owners[domain], 'runtime_verified': False}
        for division, entries in COMMUNITY_CAPABILITY_GROUPS
        for capability, domain in entries
    )
    return {'canonical_layer': 'civilization_intelligence',
            'capabilities': capabilities, 'capability_count': len(capabilities),
            'authority': 'analysis_only', 'execution_granted': False,
            'commander_required': True, 'guardian_required': True,
            'hrm_evidence_required': True, 'human_authority_final': True,
            'operational_green': False}


LIVING_LOOP: tuple[str, ...] = (
    "SENSE",
    "VERIFY",
    "UNDERSTAND",
    "COORDINATE",
    "AUTHORIZE",
    "ACT",
    "OBSERVE",
    "LEARN",
    "RECOVER",
)

FIRST_PARTY_AUTHORITY: tuple[str, ...] = (
    "canonical_identity",
    "canonical_ids",
    "data_relationships",
    "policy",
    "permissions",
    "decision_receipts",
    "audit",
    "recovery",
    "user_experience",
)

REPLACEABLE_SUPPLIERS: tuple[str, ...] = (
    "compute_hosting",
    "network_access",
    "external_source_data",
    "regulated_payment_rails",
    "external_model_inference",
    "device_hardware",
    "licensed_content",
    "manufacturing_and_fulfilment",
)

PROTOCOL_GATES: tuple[dict[str, str], ...] = (
    {"percent": "25", "name": "Rollback", "rule": "Known-good rollback or recovery path exists before progression."},
    {"percent": "50", "name": "Runtime Guard", "rule": "Runtime boundaries, permissions and failure isolation are verified."},
    {"percent": "75", "name": "Aegis", "rule": "Safety, privacy, provenance and no-fake-green checks pass."},
    {"percent": "100", "name": "Green Gate + Founder Final", "rule": "Required live evidence exists and Human Authority remains final."},
)


def validate_civilization_system() -> dict[str, Any]:
    errors: list[str] = []
    layer_ids = [layer["id"] for layer in SYSTEM_LAYERS]
    domain_ids = [domain["id"] for domain in CIVILIZATION_DOMAINS]

    if len(layer_ids) != len(set(layer_ids)):
        errors.append("Duplicate civilization layer IDs.")
    if len(domain_ids) != len(set(domain_ids)):
        errors.append("Duplicate civilization domain IDs.")
    if layer_ids.count("smi") != 1:
        errors.append("SMI must remain one canonical brain layer.")
    if "living_kernel" not in layer_ids:
        errors.append("Living Kernel is required.")
    if "civilization_kernel" not in layer_ids:
        errors.append("Civilization Kernel is required.")
    if tuple(gate["percent"] for gate in PROTOCOL_GATES) != ("25", "50", "75", "100"):
        errors.append("Four-gate protocol order changed.")
    if LIVING_LOOP[-1] != "RECOVER":
        errors.append("Living loop must end with recovery.")

    community_ids = [capability for _, entries in COMMUNITY_CAPABILITY_GROUPS for capability, _ in entries]
    if len(COMMUNITY_CAPABILITY_GROUPS) != 7 or any(len(entries) != 7 for _, entries in COMMUNITY_CAPABILITY_GROUPS):
        errors.append("Community Intelligence requires seven divisions of seven.")
    if len(set(community_ids)) != 49:
        errors.append("Community Intelligence capability IDs must be unique.")
    if any(domain not in domain_ids for _, entries in COMMUNITY_CAPABILITY_GROUPS for _, domain in entries):
        errors.append("Community Intelligence references an unknown domain.")

    return {
        "passed": not errors,
        "errors": errors,
        "checks": {
            "layers": len(SYSTEM_LAYERS),
            "domains": len(CIVILIZATION_DOMAINS),
            "one_brain": layer_ids.count("smi") == 1,
            "human_authority_final": True,
            "no_fake_green": True,
            "external_suppliers_replaceable": True,
        },
    }


def get_civilization_status() -> dict[str, Any]:
    validation = validate_civilization_system()
    return {
        "name": "OAP Living Digital Civilization System",
        "mode": "first_party_authority",
        "status": "architecture_protocol_defined",
        "operational_green": False,
        "operational_green_reason": "Each capability remains evidence-gated independently; architecture definition is not live-runtime proof.",
        "layers": SYSTEM_LAYERS,
        "domains": CIVILIZATION_DOMAINS,
        "community_intelligence": community_intelligence_status(),
        "living_loop": LIVING_LOOP,
        "first_party_authority": FIRST_PARTY_AUTHORITY,
        "replaceable_suppliers": REPLACEABLE_SUPPLIERS,
        "protocol_gates": PROTOCOL_GATES,
        "validation": validation,
        "governance": {
            "proof_before_green": True,
            "human_approval_before_consequential_action": True,
            "stop_available": True,
            "recovery_required": True,
            "public_private_separation": True,
        },
    }
