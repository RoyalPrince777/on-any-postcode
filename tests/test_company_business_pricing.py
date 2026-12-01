import pytest
from mission_control import company_intelligence as ci


@pytest.mark.parametrize("package,tier,price,ceiling", [
    ("starter","launch",7700,3080),
    ("starter","standard",14700,5880),
    ("pro","launch",24700,9880),
    ("pro","standard",49700,19880),
    ("empire","launch",77700,31080),
    ("empire","standard",149700,59880),
])
def test_price_and_margin(package,tier,price,ceiling):
    quote = ci.business_quote(package,tier,ceiling)
    assert quote["price_pence"] == price
    assert quote["cost_ceiling_pence"] == ceiling
    assert quote["contribution_pence"] == price-ceiling
    assert quote["target_met"] is True
    assert quote["commander_review_required"] is True
    assert quote["profitability_verified"] is False
    assert quote["settlement_verified"] is False
    assert quote["full_green"] is False
    assert ci.business_quote(package,tier,ceiling+1)["target_met"] is False


@pytest.mark.parametrize("cost", [-1, True, 1.5, "100"])
def test_invalid_cost(cost):
    with pytest.raises(ValueError):
        ci.business_quote("starter","launch",cost)


def test_catalogue_and_unknown_cost():
    assert len(ci.status()["business_catalogue"]) == 6
    assert ci.business_quote("starter","launch")["contribution_pence"] is None
    assert ci.business_quote("starter","launch")["target_met"] is None
    assert "Digital business card" in ci.business_quote("empire","launch")["scope"]
    assert "Mobile one-page website" not in ci.business_quote("empire","launch")["scope"]
    with pytest.raises(ValueError):
        ci.business_quote("unknown","launch")
    with pytest.raises(ValueError):
        ci.business_quote("starter","unknown")
