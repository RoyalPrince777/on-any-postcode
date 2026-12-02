from __future__ import annotations


def test_home_keeps_public_world_without_private_founder_entry(client):
    response = client.get("/world")

    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "<title>OAP World</title>" in page
    assert page.count('href="/the-spot"') == 1
    assert client.get("/the-spot").status_code == 200
    assert client.get("/world").status_code == 200
    assert 'href="/world/local-market"' in page
    market = client.get("/world/local-market").get_data(as_text=True)
    assert "LOCAL SHOP" in market
    assert 'href="/the-spot/market"' in market
    assert 'href="/pay/bank"' in page
    assert "Enter My World" in market
    assert 'href="/auth"' not in page
    assert 'href="/mission"' not in page
    assert 'href="/my-world"' not in market
    assert 'href="/mission"' not in market
    assert 'href="/auth"' not in market
    assert "Founder" not in page
    assert "NEON" not in page
    assert "SMI" not in market
    assert 'href="/world-cup"' not in page

    sport = client.get("/world-cup").get_data(as_text=True)
    assert 'id="live"' in sport
    assert 'id="teams"' in sport
    assert "🇬🇭 Ghana" in sport


def test_public_main_menu_is_commerce_only(client):
    page = client.get("/world/local-market").get_data(as_text=True)
    nav = page.split('<nav class="bottom"', 1)[1].split("</nav>", 1)[0]

    expected = (
        ("/the-spot/market", "Shop"),
        ("/sell", "Sell"),
        ("/orders", "Orders"),
        ("/pay/bank", "Pay"),
    )
    assert nav.count("<a ") == 4
    for href, label in expected:
        assert f'href="{href}"' in nav
        assert label in nav

    for noise in ("The Spot", "Link Up", "Library", "Studio", "HRM", "Guardian", "Settings"):
        assert noise not in nav


def test_public_home_and_sport_keep_only_public_post_forms(client):
    home = client.get("/world").get_data(as_text=True)
    sport = client.get("/world-cup").get_data(as_text=True)

    assert 'method="post" action="/signal"' not in home
    for route in ("/room", "/flag"):
        assert f'method="post" action="{route}"' in sport
    assert 'method="post" action="/myworld"' not in home + sport
    assert home.count('name="csrf_token"') == 0
    assert sport.count('name="csrf_token"') == 96


def test_gateway_has_three_validated_mode_links(client):
    page = client.get("/mission").get_data(as_text=True)

    assert 'href="/mission?mode=sovereign"' in page
    assert 'href="/mission?mode=mission"' in page
    assert 'href="/mission?mode=approval"' in page


def test_gateway_shows_seven_oap_intelligence_families(client):
    page = client.get("/mission").get_data(as_text=True)

    for name in (
        "Civic Intelligence",
        "Jungle Book Intelligence",
        "Animal Intelligence",
        "Matrix Intelligence",
        "Civilisation Intelligence",
        "Akan Core Intelligence",
        "Akan Animal Intelligence",
    ):
        assert name in page

    assert "GPT Intelligence" not in page
    assert "Ollama Local Intelligence" not in page



def test_public_dashboard_strips_to_shop_customer_jobs(client):
    page = client.get("/world/local-market").get_data(as_text=True)
    assert "STRIP OF NOISE" not in page
    for text in ("Signal", "Quick Actions", "OAP Status", "Library", "Studio", "Link Up", "Guardian", "HRM"):
        assert text not in page
    for href in (
        "/the-spot/market",
        "/sell",
        "/orders",
        "/pay/bank",
        "/eats",
        "/oap-map",
        "/transport/ride",
    ):
        assert f'href="{href}"' in page


def test_legacy_dashboard_urls_redirect_instead_of_404(client):
    expected = {
        "/sika": "/pay/bank",
        "/guardian": "/transport/ride",
        "/settings": "/enter-my-world?next=/my-world/settings",
        "/hrm": "/enter-my-world?next=/mission",
        "/status": "/healthz",
    }
    for source, target in expected.items():
        response = client.get(source, follow_redirects=False)
        assert response.status_code == 302
        assert response.headers["Location"].endswith(target)



def test_marketplace_home_and_shop_storefront_are_distinct_surfaces(client):
    home = client.get("/world/local-market").get_data(as_text=True)
    assert "YOUR LOCAL" in home
    assert "MARKETPLACE." in home
    assert "Local shops" in home
    assert "On the shelf" in home
    assert 'aria-label="Commerce navigation"' in home

    from pathlib import Path
    source = Path("app.py").read_text(encoding="utf-8")
    assert '@app.get("/shop/<shop_slug>")' in source
    assert '"shop.html"' in source

    shop = Path("templates/shop.html").read_text(encoding="utf-8")
    assert 'aria-label="Shop sections"' in shop
    assert 'aria-label="Shop navigation"' in shop
    assert 'oap-market-basket-v1' in shop
    assert 'class="buy market-add"' in shop
    assert 'href="/basket"' in shop


def test_marketplace_home_uses_canonical_shop_slug():
    from pathlib import Path
    source = Path("app.py").read_text(encoding="utf-8")
    home = Path("templates/home.html").read_text(encoding="utf-8")
    assert 'item["shop_slug"] = _shop_slug(item.get("seller"))' in source
    assert 'href="/shop/{{ shop.slug }}"' in home
    assert 'href="/shop/{{ product.shop_slug }}"' in home



def test_public_commerce_buttons_do_not_404(anonymous_client):
    for path in (
        "/",
        "/the-spot/market",
        "/sell",
        "/orders",
        "/basket",
        "/pay/bank",
        "/eats",
        "/oap-map",
        "/transport/ride",
        "/enter-my-world?next=/",
    ):
        response = anonymous_client.get(path, follow_redirects=False)
        assert response.status_code != 404, path
        assert response.status_code != 405, path


def test_public_marketplace_uses_clean_commerce_doors():
    from pathlib import Path
    home = Path("templates/home.html").read_text(encoding="utf-8")
    shop = Path("templates/shop.html").read_text(encoding="utf-8")
    source = Path("app.py").read_text(encoding="utf-8")

    for route in ('href="/sell"', 'href="/orders"', 'href="/basket"'):
        assert route in home + shop
    assert 'href="/the-spot/market#orders"' not in home + shop
    assert 'href="/the-spot/market#basket"' not in home + shop
    assert '@app.get("/sell")' in source
    assert '@app.get("/basket")' in source
    assert '@app.get("/orders")' in source



def test_marketplace_home_exposes_real_install_control(client):
    page = client.get("/world/local-market").get_data(as_text=True)
    assert 'data-oap-install' in page
    assert 'data-oap-install-status' in page
    assert 'href="/manifest.webmanifest"' in page
    assert 'src="/assets/oap-os.js"' in page

    manifest = client.get("/manifest.webmanifest")
    worker = client.get("/service-worker.js")
    icon192 = client.get("/assets/oap-os-icon-192.png")
    icon512 = client.get("/assets/oap-os-icon-512.png")
    assert manifest.status_code == 200
    assert worker.status_code == 200
    assert icon192.status_code == 200
    assert icon512.status_code == 200
    assert "application/manifest+json" in manifest.content_type



def test_marketplace_uses_local_shop_retail_ux():
    from pathlib import Path
    home = Path("templates/home.html").read_text(encoding="utf-8")
    shop = Path("templates/shop.html").read_text(encoding="utf-8")

    for marker in (
        'aria-label="Shop aisles"',
        "Local shops",
        "On the shelf",
        "price-ticket",
        "Search the shop",
    ):
        assert marker in home

    for marker in (
        "ON ANY POSTCODE LOCAL SHOP",
        "On the shelves",
        "Add to basket",
        'aria-label="Shop sections"',
    ):
        assert marker in shop


def test_koradaso_world_tile_opens_canonical_public_world(client):
    from html.parser import HTMLParser

    class WorldLinks(HTMLParser):
        def __init__(self):
            super().__init__()
            self.world_tiles = []

        def handle_starttag(self, tag, attrs):
            attributes = dict(attrs)
            if (
                tag == "a"
                and "tile" in attributes.get("class", "").split()
                and attributes.get("href") == "/world?source=oap-os"
            ):
                self.world_tiles.append(attributes["href"])

    browser = client.get("/koradaso")
    assert browser.status_code == 200
    links = WorldLinks()
    links.feed(browser.get_data(as_text=True))
    assert links.world_tiles == ["/world?source=oap-os"]
    world = client.get(links.world_tiles[0])
    assert world.status_code == 200
    assert world.mimetype == "text/html"
    page = world.get_data(as_text=True)
    assert 'href="/world/local-market"' in page
    market = client.get("/world/local-market").get_data(as_text=True)
    assert "YOUR LOCAL" in market
    assert "MARKETPLACE." in market
    assert 'href="/mission"' not in page
    assert 'href="/auth"' not in page


def test_world_front_door_is_consistent_and_explore_preserved(anonymous_client):
    for path in ("/world", "/world?source=oap-os"):
        response = anonymous_client.get(path)
        assert response.status_code == 200
        page = response.get_data(as_text=True)
        assert "<title>OAP World</title>" in page
        assert 'href="/world/local-market"' in page
        assert 'href="/oap-map"' in page
        assert 'id="world-query"' in page
        assert page.count('href="/the-spot"') == 1
        for private in ('href="/mission"', 'href="/auth"'):
            assert private not in page
    explore = anonymous_client.get("/world/explore", follow_redirects=True)
    assert explore.status_code == 200
    assert 'href="/arena"' in explore.get_data(as_text=True)
