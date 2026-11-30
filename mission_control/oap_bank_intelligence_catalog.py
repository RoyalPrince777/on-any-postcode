"""Read-only OAP Bank Intelligence catalog.

This module only describes first-party intelligence domains already present in
the repository. It cannot authorize activity, call providers, post journals,
settle funds, or move money.
"""

DOMAINS = (
    ("accounts", "Accounts"),
    ("payments", "Payments"),
    ("disputes", "Disputes"),
    ("submission", "Submission Evidence"),
    ("financial", "Financial Intelligence"),
    ("statements", "Financial Statements"),
    ("accounting", "Accounting Intelligence"),
    ("double-entry", "Double Entry"),
    ("journal", "Journal Integrity"),
    ("blockchain", "Blockchain Integrity"),
    ("cards", "Card Controls"),
    ("treasury", "Treasury and Liquidity"),
    ("alm", "ALM Forecasting"),
    ("reconciliation", "Runtime Reconciliation"),
    ("exceptions", "Reconciliation Exceptions"),
    ("refunds", "Refund Intelligence"),
    ("multi-currency", "Multi-Currency Revaluation"),
    ("intercompany", "Intercompany Accounting"),
    ("risk", "Risk Intelligence"),
    ("rights", "Rights and Remedy"),
    ("regulated-gates", "Regulated Evidence Gates"),
)


def status():
    return {
        "system": "OAP Bank Intelligence",
        "domain_count": len(DOMAINS),
        "domains": [{"id": key, "name": name} for key, name in DOMAINS],
        "advisory_only": True,
        "execution_authority": False,
        "provider_calling": False,
        "journal_posting": False,
        "settlement_execution": False,
        "money_movement": False,
        "human_authority_final": True,
    }


# Founder-private role overlays, not additional agent identities. Capability
# matching is a recommendation, not evidence of banking qualifications.
_LEADERSHIP = (
    ("ceo", "Bank CEO", ("Leadership analysis", "Strategy", "Institutional review"), "Coordinate the debt-free bank build; report blockers and decisions to Founder."),
    ("manager", "Bank Manager", ("Operational planning", "Readiness review", "Coordination"), "Coordinate department work, private testing and evidence handoffs."),
)
_DEPARTMENT_FIT = {
    "accounts": ("Operational analysis", "Needs analysis"),
    "payments": ("Multi-system analysis", "Interface review"),
    "disputes": ("Conflict de-escalation", "Listening synthesis"),
    "submission": ("Evidence collection", "Source checking"),
    "financial": ("Resource analysis", "Deep analysis"),
    "statements": ("Precision review", "Information organisation"),
    "accounting": ("Balance analysis", "Precision review"),
    "double-entry": ("Systems design", "Balance analysis"),
    "journal": ("Deviation analysis", "Precision review"),
    "blockchain": ("Architecture review", "Network mapping"),
    "cards": ("Security analysis", "Access mapping"),
    "treasury": ("Reserve planning", "Resource analysis"),
    "alm": ("Forecasting", "Scenario analysis"),
    "reconciliation": ("Deviation analysis", "Monitoring"),
    "exceptions": ("Constraint reasoning", "Prioritisation"),
    "refunds": ("Needs analysis", "Operational analysis"),
    "multi-currency": ("Cross-region analysis", "Country context"),
    "intercompany": ("Multi-system analysis", "Dependency analysis"),
    "risk": ("Threat modelling", "Risk strategy"),
    "rights": ("Values review", "Guardian escalation"),
    "regulated-gates": ("Boundary review", "Institutional review"),
}
_ADDITIONAL_DEPARTMENTS = (
    ("debt-free", "Debt-free product controls", ("Constraint checking", "Boundary review"), "No credit, overdrafts or customer borrowing; verify spendable funds."),
    ("physical-currency", "Physical SIKA and SEEDS", ("Reserve planning", "Precision review"), "Plan issuance, redemption and reserve reconciliation; no live issuance."),
    ("digital-currency", "Digital SIKA", ("Systems design", "Multi-system analysis"), "Review backing, double-spend prevention and value-class separation."),
    ("club", "Club and Cashback", ("Business mapping", "Opportunity review"), "Design merchant-funded benefits and sustainable rewards."),
    ("post-office", "My Post Office", ("Logistics analysis", "Local discovery"), "Plan physical cash service access and accountable handoffs."),
    ("security", "Cyber Security and Fraud", ("Security analysis", "Threat modelling"), "Review identity, fraud, privacy and incident controls."),
    ("global", "Global Banking", ("Country context", "Cross-region analysis"), "Assess cross-border needs and jurisdiction-specific constraints."),
    ("technology", "Engineering and Recovery", ("Architecture review", "Recovery planning"), "Upgrade canonical systems and prepare recovery evidence."),
    ("customer", "Customer Service", ("Communication analysis", "Needs analysis"), "Review accessibility, complaints and customer support."),
    ("commercial", "Commercial and Partnerships", ("Business mapping", "Competitive review"), "Plan service-funded revenue without customer indebtedness."),
    ("people", "Training and Governance", ("Teaching", "Stewardship analysis"), "Prepare role training and route evidence to HRM."),
    ("testing", "Private Release and Quality", ("Readiness review", "Precision review"), "Collect exact-revision evidence; no public release before Founder Final."),
)


def founder_staffing(*, registry=None):
    """Recompute advisory role fit from canonical passports on each request.

    No new passports, claimed qualifications, career stars, execution,
    appointments or financial permissions. Unmatched roles stay vacant.
    """
    from . import agents

    roster = agents.AGENT_REGISTRY if registry is None else registry
    eligible = [
        agent for agent in roster
        if agent.get("registry_status") == "ACTIVE"
        and agent.get("role_status") == "Approved"
        and agent.get("agent_id")
        and "ANALYSE" in agent.get("permissions", ())
        and "RECOMMEND" in agent.get("permissions", ())
    ]

    def pick(terms, excluded):
        wanted = {term.casefold() for term in terms}
        matches = []
        for agent in eligible:
            if agent["agent_id"] in excluded:
                continue
            capabilities = agent.get("mind", {}).get("capabilities", ())
            matched = tuple(sorted(cap for cap in capabilities if cap.casefold() in wanted))
            if matched:
                matches.append((agent, matched))
        matches.sort(key=lambda item: (-len(item[1]), str(item[0]["agent_id"])))
        if not matches:
            return None
        agent, matched = matches[0]
        return {
            "passport_id": agent["agent_id"], "name": agent["name"],
            "family": agent["family_id"], "canonical_role": agent["role"],
            "matched_capabilities": matched,
            "runtime_status": agent.get("runtime_status"),
            "provider_assignment": agent.get("mind", {}).get("provider_assignment"),
            "bank_qualification_verified": False,
            "execution_granted": False,
        }

    def assignment(key, title, terms, duty, excluded):
        lead = pick(terms, excluded)
        reviewer_exclusions = excluded | ({lead["passport_id"]} if lead else set())
        reviewer = pick(("Source checking", "Review", "Precision review", "Boundary review"), reviewer_exclusions)
        return {
            "id": key, "title": title, "duty": duty, "lead": lead,
            "reviewer": reviewer,
            "state": "recommended" if lead and reviewer else "vacant_or_incomplete",
            "selection_basis": "canonical_passport_capability_match_only",
            "runtime_evidence": "unknown", "hrm_receipt_required": True,
            "execution_granted": False, "approval_granted": False,
        }

    leadership = []
    used = set()
    for key, title, terms, duty in _LEADERSHIP:
        row = assignment(key, title, terms, duty, used)
        leadership.append(row)
        if row["lead"]:
            used.add(row["lead"]["passport_id"])
    departments = [
        assignment(key, name, _DEPARTMENT_FIT[key],
                   "Inspect canonical " + name + " controls and prepare evidence-backed recommendations.", used)
        for key, name in DOMAINS
    ]
    departments.extend(assignment(key, title, terms, duty, used)
                       for key, title, terms, duty in _ADDITIONAL_DEPARTMENTS)
    return {
        "scope": "founder_private_advisory",
        "leadership": leadership, "departments": departments,
        "department_count": len(departments),
        "selection_dynamic": True, "career_evidence_assessed": False,
        "new_passports_created": False, "agents_executed": False,
        "guardian_required": True, "hrm_required": True,
        "public_release_allowed": False, "money_movement": False,
        "human_authority_final": True,
    }
