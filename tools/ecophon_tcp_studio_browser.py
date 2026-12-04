#!/usr/bin/env python3
"""Actual Chromium controls to the already-built virtual target; no physical claims."""
import argparse
import json
from pathlib import Path
import tempfile
import threading
from playwright.sync_api import sync_playwright
from ecophon_tcp_studio import Backend, server_for


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('emulator')
    p.add_argument('xip')
    p.add_argument('output', type=Path)
    p.add_argument('--chromium', default='/usr/bin/google-chrome')
    args = p.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    takes = Path(tempfile.mkdtemp(prefix='session-', dir=args.output)).resolve()
    backend = Backend([args.emulator, args.xip, str(takes), '--interactive'], takes)
    server = server_for(backend)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    evidence = {'physical': False, 'stage': 'startup', 'result': 'FAIL'}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=args.chromium, args=['--no-sandbox'])
            page = browser.new_page(viewport={'width': 1000, 'height': 800})
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            evidence['browser'] = browser.version
            url = f'http://127.0.0.1:{server.server_port}'
            page.goto(url + '/')
            page.wait_for_function('state && state.ready && !busy', timeout=120000)
            assert page.get_by_role('button', name='RAIN', exact=True).is_disabled()

            def action(cmd, cost=1):
                evidence['stage'] = cmd
                remaining = backend.snapshot()['remaining']
                page.get_by_role('button', name=(cmd.split()[1].upper()+' + 500 ms audition' if cmd.startswith('audition ') else cmd.upper()), exact=True).click(timeout=120000)
                page.wait_for_function('n => state && state.remaining === n && !state.pending && !busy', arg=remaining-cost, timeout=120000)
                assert not backend.snapshot()['closed']

            def capture(index, sounding):
                action('capture 100')
                verify_take(index, sounding)

            def verify_take(index, sounding):
                snap = backend.snapshot()
                take = snap['takes'][-1]
                assert len(snap['takes']) == index and (take['nonzero'] > 0) == sounding
                audio = page.locator('audio').nth(index-1)
                audio.evaluate('(a)=>{a.preload="auto";a.load()}')
                page.wait_for_function('i => document.querySelectorAll("audio")[i].readyState >= 1', arg=index-1)
                duration = audio.evaluate('(a)=>a.duration')
                assert abs(duration-take['values']/88200) < .01
                response = page.request.get(url + f'/takes/{take["name"]}')
                assert response.ok and response.body() == (takes/take['name']).read_bytes()

            action('play'); action('connect')
            action('rain'); assert 'rain generation=1 ticket=1 APPLIED acknowledged' in page.locator('#receipt').inner_text()
            capture(1, True)
            action('dry'); assert 'dry generation=1 ticket=2 APPLIED acknowledged' in page.locator('#receipt').inner_text()
            capture(2, True)
            action('disconnect'); assert page.get_by_role('button', name='RAIN', exact=True).is_disabled()
            action('connect'); action('rain')
            assert 'rain generation=2 ticket=1 APPLIED acknowledged' in page.locator('#receipt').inner_text()
            capture(3, True)
            page.screenshot(path=str(args.output/'applied.png'), full_page=True)
            action('audition dry', cost=2)
            verify_take(4, True)
            assert backend.snapshot()['takes'][-1]['label'] in ('DRY APPLIED', 'DRY UNCHANGED')
            assert page.get_by_text(backend.snapshot()['takes'][-1]['label'], exact=False).count() > 0
            action('home'); capture(5, False)
            assert page.get_by_role('button', name='RAIN', exact=True).is_disabled()
            assert not errors, errors
            evidence.update(result='PASS', stage='complete', state=backend.snapshot())
            page.screenshot(path=str(args.output/'home.png'), full_page=True)
            browser.close()
    finally:
        server.shutdown(); server.server_close(); worker.join(timeout=5); backend.close()
        (args.output/'receipt.json').write_text(json.dumps(evidence, indent=2)+'\n')
    print('ACTUAL Studio browser PASS: 4 acknowledged edits, 5 browser-decoded WAVs, reconnect and HOME silence')


if __name__ == '__main__':
    main()
