"""Keep real TDA controls legible and clickable in short Android landscape."""
from pathlib import Path


def test_tda_control_layout_preserves_existing_game_actions():
    layout = Path("static/tda_controls_layout.css").read_text(encoding="utf-8")
    assert "@media (max-height: 520px)" in layout
    assert ".bottom-banner { display: none; }" in layout
    assert ".radar-caption { display: none; }" in layout
    assert ".joystick" in layout and ".actions" in layout
    assert ".actions button { min-height: 44px;" in layout
    assert ".actions .primary { min-height: 48px;" in layout
    for dangerous in ("display: none; }\n  .actions", "pointer-events: none", "touch-action: none"):
        assert dangerous not in layout

def test_private_route_serves_layout_without_overwriting_game():
    app = Path("app.py").read_text(encoding="utf-8")
    assert '"tda_controls_layout.css"' in app
    assert '"/mission/tda/controls-layout.css"' in app
    assert 'page.replace("</head>", stylesheet + "</head>", 1)' in app
    assert 'response.headers["Cache-Control"] = "private, no-store"' in app
