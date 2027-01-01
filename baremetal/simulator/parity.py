# SPDX-License-Identifier: MIT
"""Replay one public controller flow on the website worker and a development Pico."""

import inspect
import json
import os
import re

from compare import ROOT, run_console
from desktop import sample_frame

# At each stable screen, record the untouched framebuffer, then send these keys.
PLAN = [
    ('warning', 'large_icon_status', 'e'),
    ('home', 'main_menu', 'de'),
    ('tools', 'button_list', 'le'),
    ('back-home', 'main_menu', 'dre'),
    ('settings', 'button_list', 'd' * 14 + 'e'),
    ('version', 'version', 'e'),
    ('back-settings', 'button_list', 'le'),
    ('home-settings', 'main_menu', 'dre'),
    ('settings-again', 'button_list', 'd' * 7 + 'e'),
    ('advanced', 'button_list', 'e'),
    ('network', 'button_list', 'de'),
    ('testnet', 'button_list', 'le'),
    ('back-advanced', 'button_list', 'le'),
    ('testnet-settings', 'button_list', 'le'),
    ('testnet-home', 'main_menu', 'e'),
    ('seed', 'seed_finalize', 'e'),
    ('seed-options', 'button_list', 'e'),
    ('overview', 'psbt_overview', 'e'),
    ('math', 'psbt_math', 'e'),
    ('recipient', 'psbt_address_details', 'e'),
    ('change', 'psbt_change_details', 'e'),
    ('approval', 'large_icon_status', ''),  # Stop before signing.
]
OUT = ROOT / 'build/web/parity.json'


def browser_frames(url):
    from playwright.sync_api import sync_playwright

    results = {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        page.set_default_timeout(12000)
        page.add_init_script("""window.Worker = class extends Worker {
          constructor(...args) {
            super(...args);
            window.serial = 0; let warning = false;
            this.addEventListener('message', ({data}) => {
              if (data.screen) { window.serial++; window.frame = null; warning = window.serial === 2; }
              if (data.lcd && !window.frame && (!warning || data.lcd[0] === 0xfe)) window.frame = data.lcd;
            });
          }
        }""")
        page.goto(url + '/simulator/')
        previous = 0
        for name, screen, keys in PLAN:
            page.wait_for_function(
                """([before, target]) => serial > before && window.frame &&
                document.querySelector('#lcd').dataset.screen === target""",
                arg=[previous, screen + '_screen'],
            )
            previous, digest = page.evaluate("""async () => [serial,
                Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', frame)),
                  b => b.toString(16).padStart(2,'0')).join('')]""")
            results[name] = digest
            if name == 'testnet-home':
                page.locator('[data-target=seed]').click()
            if name == 'seed-options':
                page.locator('[data-target=animated]').click()
            for key in keys:
                page.keyboard.press(
                    dict(d='ArrowDown', e='Enter', l='ArrowLeft', r='ArrowRight')[key]
                )
                page.wait_for_timeout(115)
        browser.close()
    return results


def pico_script():
    targets = json.loads((ROOT.parent / 'website/static/simulator/samples.json').read_text())[
        'targets'
    ]
    grids = [sample['rows'] for sample in targets['seed'][:1] + targets['animated']]
    return (
        inspect.getsource(sample_frame)
        + '\nplan = %r\ngrids = %r\n' % (PLAN, grids)
        + (ROOT / 'simulator/pico_parity.py').read_text()
    )


def compare(browser, output):
    output = output.replace('\r\n', '\n')
    rows = re.findall(r'^@@FRAME ([a-z-]+) ([a-f0-9]{64})$', output, re.M)
    if (
        [name for name, _ in rows] != list(browser)
        or not browser
        or 'Traceback' in output.split('paste mode')[-1]
        or not re.search(r'^@@PARITY_END\n@@CONSOLE_DONE [0-9a-f]{24}$', output, re.M)
    ):
        raise ValueError('Incomplete or out-of-order Pico replay')
    return {
        name: dict(browser=browser[name], pico=digest, match=browser[name] == digest)
        for name, digest in rows
    }


if __name__ == '__main__':
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.unlink(missing_ok=True)
    frames = browser_frames(os.environ['UI_BASE_URL'])
    print('Browser replay complete. Running public Pico flow.', flush=True)
    report = compare(frames, run_console(pico_script()))
    OUT.write_text(json.dumps(report, indent=2) + '\n')
    for name, row in report.items():
        print('PASS' if row['match'] else 'DIFF', name)
    if not all(row['match'] for row in report.values()):
        raise SystemExit(1)
