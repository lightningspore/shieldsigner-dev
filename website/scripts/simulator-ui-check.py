"""Exercise the frozen app from its boot warning through a synthetic testnet spend."""

import base64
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
          if (data.screen) window.previewFrames = 0;
          if (data.lcd) {
            window.previewFrames++;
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

    def check_preview():
        # Compare the QR itself, ignoring simulated sensor grain and the native
        # progress overlay. A moving bar on a stale camera image must fail.
        page.wait_for_function("""() => {
          const target = document.querySelector('#target-qr');
          const lcd = document.querySelector('#lcd');
          const n = target.width, x = (320 - n) >> 1, y = (240 - n) >> 1;
          const h = Math.min(n, 193 - y);
          const qr = target.getContext('2d').getImageData(0, 0, n, h).data;
          const pixels = lcd.getContext('2d').getImageData(x, y, n, h).data;
          for (let i = 0; i < qr.length; i += 4) {
            if ((pixels[i] < 128) !== (qr[i] < 128)) return false;
          }
          return true;
        }""", polling=40, timeout=2500)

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

    slot = find('#card-slot')
    expect(slot).to_have_value('0')
    expect(find('#eject')).to_be_disabled()
    slot.select_option(label='SeedKeeper')
    press('deee')  # Tools → Smartcard Tools → Load Seed → Select Secret
    screen('button_list_screen')
    click('#eject')
    screen('large_icon_status_screen')  # Removal cancels even without a key press.
    expect(slot).to_have_value('0')
    slot.select_option(label='Blank Java Card')
    press('ee')
    screen('large_icon_status_screen')  # No wallet applet.
    slot.select_option(label='SeedKeeper')
    press('eeee')
    screen('seed_finalize_screen')
    page.wait_for_timeout(180)
    seed_hash = page.evaluate('frameHash')
    press('ele')
    home()
    if not mobile:
        # Delete the only secret, eject and reinsert. An empty card should
        # still be empty. Save the in-memory seed and reload the same LCD.
        press('dee' + 'ddee' + 'de')
        screen('large_icon_status_screen')
        press('elele')
        home()
        click('#eject')
        slot.select_option(label='SeedKeeper')
        press('deee')
        screen('large_icon_status_screen')
        press('edee')
        screen('large_icon_status_screen')
        press('eee')
        screen('seed_finalize_screen')
        page.wait_for_function('h => frameHash === h', arg=seed_hash)
        press('ele')
        home()
        slot.select_option(label='Satochip')
        press('deee')
        screen('large_icon_status_screen')
        first_fingerprint = page.evaluate('frameHash')
        press('ede')
        screen('seed_export_xpub_details_screen')
        press('e')
        screen('qr_display_screen')
        if os.environ.get('VERIFY_SIMULATOR_QR') == '1':
            page.wait_for_timeout(2300)
            png = find('#lcd').evaluate("lcd => lcd.toDataURL().split(',')[1]")
            xpub = subprocess.check_output(['zbarimg', '--quiet', '--raw', '-'],
                input=base64.b64decode(png), stderr=subprocess.DEVNULL)
            # embit, 24-word zero-entropy vector, testnet m/84'/1'/0'
            assert xpub.strip() == b'tpubDCWivZp6qaqCALCt8MyLqAb3awnWm4hfbBPjdZqirYFXYeZ5YsfbWVaPacULZTGtK1RPBSZ92UWNjnhL4fB9UVrF2FjgW8cgmBjxPBmB4iB'
        press('e')
        screen('button_list_screen')
        press('ddede')  # Reset Card → Reset.
        screen('large_icon_status_screen')
        press('eee')  # Initialise with the 12-word seed loaded from SeedKeeper.
        screen('large_icon_status_screen')
        press('ee')
        screen('large_icon_status_screen')
        assert page.evaluate('frameHash') != first_fingerprint
        press('ede')
        screen('seed_export_xpub_details_screen')
    click('#reset')
    screen('opening_splash_screen')
    expect(slot).to_have_value('0')
    startup()
    print(width, 'Virtual card insertion, removal, card actions and restart passed', flush=True)

    if mobile:
        click('header .menu')
        expect(find('#mobile-nav')).to_be_visible()
        click('header .menu')
        expect(find('#mobile-nav')).to_be_hidden()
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
        click('[data-target=nothing]')
        press('e')
        screen('camera')
        page.wait_for_function('() => window.previewFrames >= 3')
        click('[data-target=animated]')
        click('#pause')
        check_preview()
        for _ in range(3):
            click('#next-frame')
            check_preview()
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
    click('#reset')
    screen('opening_splash_screen')
    startup()
    if mobile:
        click('[data-target=seed]')  # A stationary QR must also work.
    press('dee')
    screen('camera')

    def capture():
        # The firmware needs five distinct preview samples and a key release.
        page.wait_for_function('() => window.previewFrames >= 9')
        press('e')
        page.wait_for_timeout(350)

    capture()
    if not mobile:
        press('l')  # Reshoot, then collect a new pool.
        capture()
    press('r')
    screen('button_list_screen')
    press('de' if mobile else 'e')
    screen('large_icon_status_screen')
    press('e')
    screen('seed_words_screen')
    pages = 6 if mobile else 3
    for _ in range(pages):
        screen('seed_words_screen')
        press('e')
    screen('button_list_screen')
    press('dde')  # Skip the optional backup quiz for this public fixture.
    screen('seed_finalize_screen')
    print(width, 'Camera capture through', pages * 4, 'words and finalization passed', flush=True)

    # A guide link must reach the firmware even when the slot is selected
    # before the worker has booted. Check the screens, not just the dropdown.
    page.goto(base + '/simulator/?card=seedkeeper')
    startup()
    press('deeee')
    screen('seed_finalize_screen')
    page.wait_for_function('h => frameHash === h', arg=seed_hash)
    page.goto(base + '/simulator/?card=satochip')
    startup()
    press('deee')
    screen('large_icon_status_screen')
    press('ede')
    screen('seed_export_xpub_details_screen')
    print(width, 'Guide links reached SeedKeeper load and Satochip export', flush=True)

    assert not errors, errors
    assert not any('/cdn-cgi/rum' in url for url in requests), requests
    assert all(url.startswith(base + '/') for url in requests), requests
    assert any('/signer.wasm' in url for url in requests)
    page.close()
    print(width, 'Clean restart and local assets passed', flush=True)


with sync_playwright() as pw:
    browser = pw.chromium.launch()
    for dimensions in [(1440, 980), (390, 844)]:
        exercise(browser, *dimensions)
    browser.close()
