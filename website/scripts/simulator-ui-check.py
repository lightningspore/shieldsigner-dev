"""Exercise the frozen app from its boot warning through a synthetic testnet spend."""

import json
import os
import subprocess
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

base = os.environ.get('UI_BASE_URL', 'http://127.0.0.1:8030').rstrip('/')
artifacts = Path('artifacts')
artifacts.mkdir(exist_ok=True)
hashes = json.loads(Path('../baremetal/simulator/frames.json').read_text())
keys = dict(u='ArrowUp', d='ArrowDown', l='ArrowLeft', r='ArrowRight', e='Enter')


def exercise(browser, width, height):
    mobile = width < 500
    page = browser.new_page(viewport={'width': width, 'height': height}, has_touch=mobile)
    page.set_default_timeout(15000)
    errors, requests = [], []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.on('request', lambda request: requests.append(request.url))
    # Observe the real worker output without adding a debug API to the site.
    page.add_init_script("""window.Worker = class extends Worker {
      constructor(...args) {
        super(...args);
        this.addEventListener('message', async ({data}) => {
          if (data.lcd) {
            const bytes = await crypto.subtle.digest('SHA-256', data.lcd);
            window.frameHash = Array.from(new Uint8Array(bytes), x=>x.toString(16).padStart(2,'0')).join('');
          }
        });
      }
    }""")
    page.goto(base + '/simulator/')
    find = page.locator

    def screen(name):
        expect(find('#lcd')).to_have_attribute('data-screen', name, timeout=15000)

    def click(selector):
        find(selector).click()

    def press(seq):
        for key in seq:
            page.keyboard.press(keys[key])
            # Allow both the active and released phases of the firmware debouncer.
            page.wait_for_timeout(110)

    def home():
        screen('main_menu_screen')
        page.wait_for_function('h => window.frameHash === h', arg=hashes['home-scan'])

    def startup():
        screen('large_icon_status_screen')
        if mobile:
            find('.mobile-keys [data-key=Select]').tap()
        else:
            click('.pad [data-key=Select]')
        home()

    startup()
    page.screenshot(path=artifacts / f'simulator-{width}.png', full_page=True)
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    expect(find('#target-view')).to_be_disabled()
    press('e')
    screen('camera')
    click('[data-target=text]')
    screen('large_icon_status_screen')
    original = find('#target-caption').inner_text()
    click('#shuffle')
    assert find('#target-caption').inner_text() != original
    press('e')
    home()
    print(width, 'Home hash, camera and unknown QR passed', flush=True)

    if mobile:
        click('[data-target=seed]')
        click('[data-words="24"]')
        click('#target-view')
        expect(find('#large-target')).to_be_visible()
        page.keyboard.press('Escape')
        find('.mobile-keys [data-key=Right]').tap()
        page.wait_for_function('h => window.frameHash === h', arg=hashes['home-seeds'])
        press('e')
        screen('button_list_screen')
        press('e')
        screen('seed_finalize_screen')
        page.screenshot(path=artifacts / 'simulator-seed-390.png', full_page=True)
    else:
        click('[data-target=nothing]')
        press('de')
        screen('button_list_screen')
        press('e')
        screen('camera')
        press('l')
        screen('button_list_screen')
        press('le')
        home()
        press('dre')
        screen('button_list_screen')
        press('d'*14 + 'e')
        screen('version_screen')
        press('ele')
        home()
        print(width, 'Tools and Settings → Version passed', flush=True)
        # Settings → Advanced → Bitcoin network → Testnet, then back to Home.
        press('dre' + 'd'*7 + 'eede' + 'le'*3)
        home()
        click('[data-target=seed]')
        press('e')
        screen('seed_finalize_screen')
        press('e')
        screen('button_list_screen')
        click('[data-target=animated]')
        click('#pause')
        press('e')
        screen('camera')
        click('#next-frame')
        page.wait_for_timeout(350)
        screen('camera')
        page.screenshot(path=artifacts / 'simulator-parts-1440.png', full_page=True)
        click('#pause')
        screen('psbt_overview_screen')
        page.screenshot(path=artifacts / 'simulator-review-1440.png', full_page=True)
        for name in ('psbt_math', 'psbt_address_details', 'psbt_change_details',
                     'large_icon_status', 'qr_display'):
            press('e')
            screen(name + '_screen')
        if os.environ.get('VERIFY_SIMULATOR_QR') == '1':
            # Allow the native brightness tip to clear, then sample the actual
            # canvas. Only the public fixture is used. No wallet files or webcam.
            page.wait_for_timeout(2300)
            frames = find('#lcd').evaluate('''async lcd => {
              const frames = [];
              for (let i = 0; i < 48; ++i) {
                frames.push(lcd.toDataURL().split(',')[1]);
                await new Promise(resolve => setTimeout(resolve, 100));
              }
              return frames;
            }''')
            subprocess.run(
                ['uv', 'run', '--python', '3.13', '--with', 'embit==0.8.0',
                 '--with', 'urtypes==1.0.1', 'python', '../baremetal/simulator/verify_web.py'],
                input='\n'.join(frames).encode('ascii'), check=True,
            )
        print(width, 'Testnet seed, UR reassembly, review and signed QR passed', flush=True)
    click('#reset')
    screen('opening_splash_screen')
    startup()
    press('re')
    screen('button_list_screen')
    click('[data-target=nothing]')
    press('e')
    screen('camera')  # The prior seed did not survive restart.
    assert not errors, errors
    assert all(url.startswith(base + '/') for url in requests), requests
    assert any('/signer.wasm' in url for url in requests)
    page.close()
    print(width, 'Clean restart and local assets passed', flush=True)


with sync_playwright() as pw:
    browser = pw.chromium.launch()
    for dimensions in [(1440, 980), (390, 844)]:
        exercise(browser, *dimensions)
    browser.close()
