"""War Room navigation remains accessible without duplicated shortcut buttons."""
from pathlib import Path

TEMPLATE = Path("mission_control/templates/war_room.html")

def test_war_room_keeps_one_research_and_routes_destination():
    page = TEMPLATE.read_text(encoding="utf-8")
    assert page.count('href="/smi/brain/evidence-runner/run?command=war_room"') == 1
    assert page.count('href="/mission/war-room/routes"') == 1

def test_war_room_keeps_security_governance_controls():
    page = TEMPLATE.read_text(encoding="utf-8")
    for element in ('js-war-action', 'js-recovery-proof', 'js-founder-final', 'js-complete-green'):
        assert element in page
