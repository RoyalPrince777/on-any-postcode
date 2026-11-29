"""Alliance selection is deterministic and never an execution grant."""

from oap.smi.alliance_selection import select_alliance, select_business_alliance


def test_code_mission_selects_neo() -> None:
    result = select_alliance("TECHNICAL", "review github code")
    assert "Neo" in result.specialists
    assert result.advisory_only and result.founder_final


def test_no_queen_bee_without_distributed_work() -> None:
    result = select_alliance("TECHNICAL", "swarm parallel agents")
    assert "Queen Bee" not in result.specialists
    assert "scale_out_swarm" in result.unassigned_capabilities


def test_queen_bee_when_distributed_work_is_explicit() -> None:
    result = select_alliance(
        "TECHNICAL", "swarm parallel agents", distributed_work=True
    )
    assert "Queen Bee" in result.specialists


def test_no_duplicated_specialists() -> None:
    result = select_alliance("TECHNICAL", "code review refactor test")
    assert len(result.specialists) == len(set(result.specialists))

def test_business_alliance_uses_only_approved_names_and_reuses_advisers():
    assignments = select_business_alliance(
        "SEO and market research and pricing strategy", {"Spider", "Owl"},
    )
    assert {item["profile_id"]: item["adviser"] for item in assignments} == {
        "market_research": "Spider", "pricing_strategy": "Owl", "seo": "Spider",
    }
    assert all(item["advisory_only"] and not item["execution_granted"] for item in assignments)
    assert select_business_alliance("SEO", set())[0]["adviser"] is None
    assert select_business_alliance("ordinary greeting", {"Spider"}) == ()
