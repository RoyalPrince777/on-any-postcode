"""Recovered TDA shop overlay must not invent retail or enable entrances."""
from pathlib import Path

def test_tda_retail_overlay_is_source_guarded():
    source = Path("static/tda_mitcham_retail.js").read_text(encoding="utf-8")
    assert 'b.tags.name === names[String(b.id)]' in source
    assert 'entranceEnabled:false' in source
    assert 'entranceStatus:"requires_collision_acceptance"' in source
    for name in ("Lidl", "Asda", "Hoo Hing"):
        assert name in source

def test_tda_retail_overlay_does_not_replace_game():
    source = Path("static/tda_mitcham_retail.js").read_text(encoding="utf-8")
    assert "window.location" not in source
    assert "scene.collisionsEnabled" not in source
    assert "localStorage" not in source
