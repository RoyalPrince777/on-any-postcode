from pathlib import Path

from jinja2 import Environment

ROOT = Path(__file__).resolve().parents[1]

def test_royal_public_navigation_recovered():
    source = (ROOT / "mission_control/templates/linkup.html").read_text()
    Environment().parse(source)
    public, private = source.split('<main class="linkup-shell"', 1)
    assert "PUBLIC · CONNECT · CREATE" in public
    for cls, count in (("linkup-royal-tools", 9), ("linkup-royal-bottom", 5)):
        nav = public.split('<nav class="' + cls + '"', 1)[1].split("</nav>", 1)[0]
        assert nav.count("<a ") == count
    assert public.count('class="linkup-royal-card"') == 3
    assert "{% if not auth_user %}" in public
    assert "data-linkup-thread" in private
    assert "oap_csrf_token" in private
    assert "my_card_page" in public



def test_public_navigation_security_contract():
    source = (ROOT / "mission_control/templates/linkup.html").read_text()
    public = source.split('<main class="linkup-shell"', 1)[0]
    auth = "url_for('auth_page', next=url_for('linkup_front_door'))"
    assert public.count(auth) == 4
    assert public.count("capability_slug='discovery'") == 2
    assert "capability_slug='signal'" in public
    assert "Nearby location discovery is unavailable here." in public
    assert "data-oap-live-spot-control" not in public
