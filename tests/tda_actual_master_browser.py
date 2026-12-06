import hashlib
import math
import os
import tempfile
import threading
import zipfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


# Opt-in acceptance on the existing private route; default master archive diagnostic
# below is retained unchanged. Never start a second server for this mode.
def majestic_private_acceptance():
    import json
    origin = 'http://127.0.0.1:5000'
    route = origin + '/mission/tda/'
    state = Path(os.environ['OAP_TDA_BROWSER_STORAGE_STATE']).resolve(strict=True)
    manifest = json.loads(Path(os.environ['OAP_TDA_MAJESTIC_MANIFEST']).read_text())
    candidate = manifest['candidate']
    required = ('game.js', 'mitcham.js', 'map_data.js', 'vendor/babylon.js',
                'movement.js', 'physics.js', 'ai_city.js')
    save_key = 'mtown_3d_expanded_v1_recovered_geography'
    position = """() => {const hero = BABYLON.EngineStore.LastCreatedScene.getTransformNodeByName('hero');
        return [hero.position.x, hero.position.z];}"""
    with sync_playwright() as p:
        browser = p.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader',
                                           '--enable-unsafe-swiftshader'])
        try:
            anonymous = browser.new_context()
            for name in ('', *required):
                assert anonymous.request.get(route + name).status == 404, 'Anonymous asset boundary'
            anonymous.close()
            ctx = browser.new_context(storage_state=str(state), viewport={'width':844,'height':390},
                                      has_touch=True)
            for name in required:
                response = ctx.request.get(route + name)
                assert response.status == 200, 'Authenticated asset unavailable: ' + name
                assert hashlib.sha256(response.body()).hexdigest() == candidate[name], 'Asset digest mismatch: ' + name
            page = ctx.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.route('**/*', lambda req: req.continue_() if req.request.url.startswith(origin + '/') else req.abort())
            page.goto(route)
            page.wait_for_function('window.TDA?.firstFrame === true', timeout=90000)
            portal = page.evaluate('window.TDA.majesticShop?.point')
            assert portal and len(portal) == 2 and all(math.isfinite(v) for v in portal)
            # Seed a deterministic checkpoint through the existing save schema, in
            # this isolated browser context only. This is not an exterior walk test.
            page.evaluate("window.dispatchEvent(new Event('tda:save'))")
            saved = page.evaluate('(key) => JSON.parse(localStorage.getItem(key))', save_key)
            assert saved and 'hero' in saved
            saved['hero'] = portal
            saved.setdefault('facing', {})['hero'] = 0
            page.evaluate('([key, save]) => localStorage.setItem(key, JSON.stringify(save))', [save_key, saved])
            page.reload()
            page.wait_for_function('window.TDA?.firstFrame === true', timeout=90000)
            page.locator('#free').click()
            expect(page.locator('#enter')).to_have_text('ENTER SHOP', timeout=15000)
            assert math.dist(page.evaluate(position), portal) < .15
            page.locator('#enter').click()
            page.wait_for_function('window.TDA.majesticShop.inside === true')
            expect(page.locator('#street-dialogue')).to_be_visible()
            expect(page.locator('#street-dialogue')).to_contain_text('MAJESTIC WAY SHOP')
            page.locator('#street-dialogue button').click()
            before = page.evaluate(position)
            page.keyboard.down('w')
            try:
                page.wait_for_function(
                    """(start) => BABYLON.EngineStore.LastCreatedScene.getTransformNodeByName('hero').position.z
                    > start + 3""", arg=before[1], timeout=20000)
                page.wait_for_timeout(1800)
            finally:
                page.keyboard.up('w')
            after = page.evaluate(position)
            assert 3 < after[1] - before[1] < 5.25, 'Counter collision/movement'
            page.evaluate("window.dispatchEvent(new Event('tda:save'))")
            inside_save = page.evaluate('(key) => JSON.parse(localStorage.getItem(key))', save_key)
            assert math.dist(inside_save['hero'], portal) < .15, 'Interior save must retain safe exterior return'
            expect(page.locator('#enter')).to_have_text('LEAVE SHOP')
            page.locator('#enter').click()
            page.wait_for_function('window.TDA.majesticShop.inside === false')
            assert math.dist(page.evaluate(position), portal) < .15
            assert not errors, errors
            print('Majestic Way authenticated browser: asset hashes, first frame, seeded interaction, counter collision, save and exit passed')
            ctx.close()
        finally:
            browser.close()


if os.environ.get('OAP_TDA_MAJESTIC_ACCEPT') == '1':
    majestic_private_acceptance()
    raise SystemExit(0)

archive = Path.home() / '.oap/private/tda/TDA_LONDON_FULL_MASTER.zip'
assert hashlib.sha256(archive.read_bytes()).hexdigest() == '3d0485d33aa63bb083f932f956147d3b5816a3d4dd7b37f2652ff4ac062b2fd6', 'Master digest mismatch'
with tempfile.TemporaryDirectory() as tmp:
    with zipfile.ZipFile(archive) as z:
        prefix = 'TDA_Majestic_Consolidated/source/static/tda_london/'
        for name in ('index.html','vendor/babylon.js','movement.js','map_data.js','mitcham.js','physics.js','game.js'):
            target = Path(tmp) / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(z.read(prefix + name))
    server = ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=tmp))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    origin = f'http://127.0.0.1:{server.server_port}'
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader'])
            page = browser.new_page(viewport={'width': 844,'height':390},has_touch=True)
            errors = []
            page.on('pageerror',lambda e: errors.append(str(e)))
            page.route('**/*',lambda route: route.continue_() if route.request.url.startswith(origin+'/') else route.abort())
            page.goto(origin+'/index.html')
            page.wait_for_function('window.TDA?.firstFrame === true',timeout=90000)
            expect(page.locator('#menu')).to_be_visible()
            page.locator('#free').click()
            expect(page.locator('#menu')).to_be_hidden()
            page.wait_for_function('window.TDA.paused === false')
            pos = "() => {const s=BABYLON.EngineStore.LastCreatedScene;const h=s.getTransformNodeByName('hero');return [h.position.x,h.position.z]}"
            before = page.evaluate(pos)
            page.keyboard.down('w')
            page.wait_for_timeout(1800)
            page.keyboard.up('w')
            after = page.evaluate(pos)
            assert math.dist(before,after)>0.05, (before,after)
            page.locator('#map-toggle').click()
            expect(page.locator('#map-panel')).to_be_visible()
            page.locator('#map-close').click()
            page.locator('#reset').click()
            page.evaluate("window.dispatchEvent(new Event('tda:save'))")
            saved = page.evaluate("JSON.parse(localStorage.getItem('mtown_3d_expanded_v1_recovered_geography'))")
            assert saved and len(saved['hero']) == 2
            assert not errors, errors
            evidence = Path.home() / '.oap/private/tda/evidence'
            evidence.mkdir(mode=0o700, exist_ok=True)
            page.screenshot(path=str(evidence / ('gameplay-' + str(os.getpid()) + '.png')))
            print('TDA actual master: first frame, free roam movement, map, recovery and local save passed')
            browser.close()
    finally:
        server.shutdown()
