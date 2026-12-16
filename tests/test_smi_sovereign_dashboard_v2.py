from pathlib import Path

from mission_control import smi_73_signal_field

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "mission_control" / "templates" / "smi_command_dashboard.html"


def test_sovereign_dashboard_uses_canonical_mission_to_100_architecture():
    status = smi_73_signal_field.definition_status()
    assert status["signal_count"] == 73
    assert status["major_dimension_count"] == 21
    assert status["star_gate_count"] == 7
    assert status["reviewer_count"] == 14
    assert status["upgrade_only"] is True
    assert status["truth_mode"] is True


def test_sovereign_dashboard_front_surface_is_low_noise_and_control_first():
    html = TEMPLATE.read_text(encoding="utf-8")
    required = (
        "Sovereign Megaverse Intelligence",
        "Your intelligence, visible without the noise.",
        "Essential controls",
        "SMI Character",
        "Movement Intelligence",
        "Learning Intelligence",
        "War Room",
        "Mission to 100",
        "Live excluded",
        "Human Authority final",
    )
    for phrase in required:
        assert phrase in html

    # The old telecom/graphs/monitors blocks remain available in backend evidence
    # but must not dominate the sovereign front surface.
    assert ">Graphs<" not in html
    assert ">Monitors<" not in html
    assert "Telecom truth review" not in html


def test_sovereign_dashboard_preserves_one_front_door_and_deeper_systems():
    html = TEMPLATE.read_text(encoding="utf-8")
    for route in (
        "/mission/smi",
        "/mission/war-room",
        "/mission/agents",
        "/movement",
        "/mission/brain",
    ):
        assert route in html
    assert "ONE WORLD · ONE FRONT DOOR · MANY SYSTEMS INSIDE" in html


def test_mobile_menu_preserves_scrollable_navigation_targets():
    html = TEMPLATE.read_text(encoding="utf-8")
    assert '<nav aria-label="SMI main menu">' in html
    assert "overflow-x:auto" in html
    assert ".rail nav{display:flex;gap:6px;margin:0;width:max-content;flex:0 0 auto}" in html
    assert ".rail a{min-width:68px;min-height:56px;flex-shrink:0}" in html
    assert 'aria-label="Open Founder Final gate"' in html


def test_royal_reference_does_not_show_unverified_full_green_dial():
    html = TEMPLATE.read_text(encoding="utf-8")
    assert "conic-gradient(var(--green) 0 360deg" not in html
    assert "Mission completion unverified" in html
    assert ".brand h1{color:var(--gold)" in html


def test_koradaso_reference_retains_address_confirmation_and_mail_route():
    html = (ROOT / "templates" / "koradaso_internet.html").read_text(encoding="utf-8")
    assert 'href="/mail"' in html
    assert 'window.confirm("OPEN WEB' in html
    assert 'url.protocol!=="https:"' in html
    assert "No offline private-data access." in html


def test_koradaso_seven_tiles_do_not_link_to_private_smi_or_fake_downloads():
    html = (ROOT / "templates" / "koradaso_internet.html").read_text(encoding="utf-8")
    grid = html.split('<div class="grid">', 1)[1].split('<nav class="nav"', 1)[0]
    assert grid.count('class="tile"') == 7
    assert grid.count('aria-disabled="true"') == 1
    assert 'href="/settings"' in grid
    assert 'href="/mission' not in grid
    assert 'href="/downloads"' not in grid
    assert 'href="/studio"' in grid and 'href="/library"' in html
    assert 'Public Studio Intelligence' in grid


def test_reference_prioritises_character_and_preserves_truth_boundary():
    html = TEMPLATE.read_text(encoding="utf-8")
    assert html.index('<section class="hero">') < html.index('aria-labelledby="important-signals-title"')
    assert 'grid-template-columns:184px minmax(0,1fr)' in html
    assert 'CHARACTER DISPLAY · LIVE MOTION UNVERIFIED' in html
    assert 'Mission completion unverified' in html
    assert '🟢 software' not in html
    assert '🟣 software model' in html
    assert 'aria-label="Open Founder Final gate"' in html
