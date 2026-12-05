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
