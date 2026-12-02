from __future__ import annotations

from collections import Counter
from html.parser import HTMLParser
from pathlib import Path


class _IdCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: list[str] = []

    def handle_starttag(self, tag, attrs):
        del tag
        values = dict(attrs)
        if values.get("id"):
            self.ids.append(values["id"])


def _duplicate_ids(markup: str) -> set[str]:
    parser = _IdCollector()
    parser.feed(markup)
    counts = Counter(parser.ids)
    return {element_id for element_id, count in counts.items() if count > 1}


def test_home_and_mission_have_no_duplicate_ids(client):
    home = client.get("/world").get_data(as_text=True)
    mission = client.get("/mission").get_data(as_text=True)
    agents = client.get("/mission/agents").get_data(as_text=True)
    brain = client.get("/mission/brain").get_data(as_text=True)
    infrastructure = client.get("/mission/infrastructure").get_data(as_text=True)
    linkup = client.get("/linkup").get_data(as_text=True)
    organism = client.get("/mission/organism").get_data(as_text=True)
    languages = client.get("/world/languages").get_data(as_text=True)
    carnival = client.get("/world/carnival").get_data(as_text=True)

    assert _duplicate_ids(home) == set()
    assert _duplicate_ids(mission) == set()
    assert _duplicate_ids(agents) == set()
    assert _duplicate_ids(brain) == set()
    assert _duplicate_ids(infrastructure) == set()
    assert _duplicate_ids(linkup) == set()
    assert _duplicate_ids(organism) == set()
    assert _duplicate_ids(languages) == set()
    assert _duplicate_ids(carnival) == set()


def test_navigation_and_authority_landmarks_are_labelled(client):
    home = client.get("/world").get_data(as_text=True)
    mission = client.get("/mission").get_data(as_text=True)
    agents = client.get("/mission/agents").get_data(as_text=True)
    brain = client.get("/mission/brain").get_data(as_text=True)
    infrastructure = client.get("/mission/infrastructure").get_data(as_text=True)
    linkup = client.get("/linkup").get_data(as_text=True)
    organism = client.get("/mission/organism").get_data(as_text=True)
    languages = client.get("/world/languages").get_data(as_text=True)
    carnival = client.get("/world/carnival").get_data(as_text=True)

    market = client.get("/world/local-market").get_data(as_text=True)
    assert 'aria-label="OAP World"' in home
    assert 'aria-label="Commerce navigation"' in market
    assert 'aria-label="Customer and shop actions"' in market
    assert _duplicate_ids(market) == set()
    assert 'aria-label="Mission Control modes"' in mission
    assert 'aria-current="page"' in mission
    assert 'aria-label="OAP Intelligence families"' in agents
    assert 'aria-label="Human Authority status"' in agents
    assert 'aria-label="SMI processing cycle"' in brain
    assert 'aria-label="Human Authority status"' in brain
    assert 'aria-label="Human Authority status"' in infrastructure
    assert 'aria-labelledby="infrastructure-scope-title"' in infrastructure
    assert 'aria-label="Private Link Up messenger"' in linkup
    assert 'aria-label="Link Ups"' in linkup
    assert 'aria-label="Open chat"' in linkup
    assert 'aria-label="OAP governance law"' in organism
    assert 'aria-label="Human Authority status"' in organism
    assert 'aria-label="Seven-continent language selector"' in languages
    assert 'aria-label="Language learning privacy boundary"' in languages
    assert 'aria-label="Carnival Intelligence sections"' in carnival
    assert 'aria-label="Carnival Intelligence decision boundary"' in carnival


def test_mobile_layout_rule_is_present():
    css_path = (
        Path(__file__).resolve().parents[1]
        / "mission_control"
        / "static"
        / "mission_control.css"
    )
    css = css_path.read_text(encoding="utf-8")

    assert "@media (max-width: 768px)" in css
    assert ".mc-mode-nav" in css
