"""Six static-site journeys, client-side filters, and no-JS content access."""
import json
import csv
import io
import os
from pathlib import Path
from zipfile import ZipFile
from playwright.sync_api import sync_playwright

base = os.environ.get('UI_BASE_URL', 'http://127.0.0.1:8031')
artifacts = Path('artifacts'); artifacts.mkdir(exist_ok=True)
slugs = ['pcb','parts','compile','flash','use','cards']
def applet_guide(page, width):
    guide = base + '/guides/smartcard-applets/'
    page.goto(base + '/guides/appendix/')
    page.locator('#cards [data-guide=smartcard-applets]').click()
    page.wait_for_url(guide)
    picker = page.get_by_role('tablist')
    def tab(name):
        return picker.get_by_role('tab', name=name, exact=True)
    assert picker.get_by_role('tab').count() == 4

    def check(name):
        key = name.lower()
        assert tab(name).get_attribute('aria-selected') == 'true'
        assert page.get_by_role('tabpanel').get_attribute('id') == 'panel-' + key
        assert page.locator(f'.applet-art .face-{key}').is_visible()
        assert page.locator('.applet-art [class^=face-]:visible').count() == 1
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')

    check('SeedKeeper')
    for image in page.locator('.applet-notes img').all():
        assert image.evaluate('(img) => img.complete && img.naturalWidth === 320 && img.naturalHeight === 240')
    page.screenshot(path=str(artifacts/f'applets-{width}.png'), full_page=True)
    tab('SeedKeeper').press('ArrowRight')
    check('Satochip')
    page.reload()
    check('Satochip')
    assert picker.bounding_box()['y'] >= 0
    tab('Satochip').press('End')
    check('Gallery')
    page.get_by_role('link', name='View Moon').click()
    page.wait_for_function('document.querySelector("#moon[open] img")?.naturalWidth === 160')
    page.keyboard.press('Escape')
    assert not page.locator('#moon').is_visible()
    tab('Cinema').click()
    check('Cinema')
    page.get_by_role('link', name='Play Ocean').click()
    page.wait_for_function('document.querySelector("#ocean[open] video")?.currentTime > 0')
    assert page.locator('#ocean video').evaluate('v => v.muted && Math.abs(v.duration - 12) < .05')
    page.get_by_role('button', name='Close').click()
    page.wait_for_function('document.querySelector("#ocean video").paused')
    tab('Cinema').press('Home')
    check('SeedKeeper')
    page.get_by_role('link', name='See the Pico screens').click()
    page.wait_for_url(guide + '#on-the-pico')
    for name, value in [('Satochip', '2'), ('SeedKeeper', '1')]:
        page.goto(guide + '#' + name.lower())
        check(name)
        page.get_by_role('link', name=f'Try {name} in the simulator').click()
        page.locator('.bench').wait_for()
        assert page.locator('#card-slot').input_value() == value
        assert page.locator('#eject').is_enabled()
        page.locator('#reset').click()
        assert page.locator('#card-slot').input_value() == '0'
    page.goto(base + '/simulator/?card=unknown')
    page.locator('.bench').wait_for()
    assert page.locator('#card-slot').input_value() == '0'

with sync_playwright() as p:
    browser = p.chromium.launch()
    for width, height in [(1440,1000),(390,844)]:
        context = browser.new_context(viewport={'width':width,'height':height}, permissions=['clipboard-read','clipboard-write'])
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(base)
        page.locator('.board-frame .front').wait_for()
        assert page.locator('.board-frame .front').evaluate('(img) => img.complete && img.naturalWidth > 0')
        assert page.locator('.guide-steps a').count() == 5
        for name, selector in [('Silkscreen', '.front'), ('Back', '.rear'), ('Display', '.lcd img')]:
            page.locator('.view-controls').get_by_role('button',name=name).click()
            page.locator('.board-frame '+selector).evaluate('(img) => img.decode()')
            assert page.locator('.board-frame '+selector).is_visible()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), name
        assert json.loads((Path(__file__).resolve().parents[1]/'version.json').read_text())['version'] in page.locator('footer').inner_text()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Homepage overflows'
        page.screenshot(path=str(artifacts/f'home-{width}.png'), full_page=True)
        gallery = page.locator('#pcb-views')
        assert gallery.locator('.pcb-face').count() == 2
        for photo in gallery.locator('img').all():
            photo.scroll_into_view_if_needed()
            photo.evaluate('(img) => img.decode()')
            assert photo.evaluate('(img) => img.naturalWidth === 2800')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'PCB views overflow'
        gallery.screenshot(path=str(artifacts/f'pcb-views-{width}.png'))
        with page.expect_popup() as image_window:
            gallery.get_by_role('link', name='Open full-size ↗', exact=True).first.click()
        image_window.value.wait_for_load_state()
        assert '/board-top.png' in image_window.value.url
        image_window.value.close()
        page.locator('.guide-steps a').first.click()
        page.wait_for_url('**/build/pcb/')
        page.locator('.step-check input').first.check()
        page.reload()
        assert page.locator('.step-check input').first.is_checked(), 'Checklist did not persist'
        with page.expect_download() as download:
            page.locator('.order-launch').get_by_role('link',name='Download JLC order files').click()
        target = artifacts/f'order-{width}.zip'
        download.value.save_as(target)
        with ZipFile(target) as archive:
            bom = list(csv.DictReader(io.StringIO(archive.read('bom-jlcpcb.csv').decode())))
            assert len(bom)==19
            assert sum(len(row["Designator"].split(",")) for row in bom)==46
        for slug in slugs:
            page.goto(base+f'/build/{slug}/')
            page.locator('h1').wait_for()
            assert page.locator('h1').count()==1
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), f'{slug} overflows'
            if slug in {'pcb','parts','compile','flash','cards'}:
                page.screenshot(path=str(artifacts/f'{slug}-{width}.png'), full_page=True)
        page.goto(base+'/build/parts/?scope=carrier')
        assert page.locator('#parts-results tbody tr').count()==18
        page.locator('#board-variant').select_option('standard')
        page.wait_for_function("document.querySelectorAll('#parts-results tbody tr').length===21")
        assert '43 fitted pieces' in page.locator('#parts-results').inner_text()
        page.locator('#board-variant').select_option('modular')
        page.wait_for_function("document.querySelectorAll('#parts-results tbody tr').length===18")
        page.locator('#part-query').fill('C603')
        page.locator('#board-quantity').fill('5')
        page.locator('#board-quantity').dispatch_event('change')
        page.wait_for_function("document.querySelectorAll('#parts-results tbody tr').length===1 && document.querySelector('#parts-results tbody tr td:nth-child(4)').textContent.trim()==='15' && document.querySelector('#parts-results').innerText.includes('C602,C603,C604')")
        assert page.locator('#parts-results tbody tr').count()==1
        assert 'C28323' in page.locator('#parts-results').inner_text()
        assert '1 µF' in page.locator('#parts-results').inner_text()
        assert '50 V' in page.locator('#parts-results').inner_text()
        page.locator('#part-query').fill('not-a-part')
        page.wait_for_function("document.querySelector('#parts-results').innerText.includes('No matching parts')")
        page.locator('#part-query').fill('')
        page.wait_for_function("document.querySelectorAll('#parts-results tbody tr').length===18")
        page.locator('#part-scope').select_option('system')
        page.wait_for_function("document.querySelectorAll('#parts-results .system-part').length===16")
        page.goto(base+'/build/compile/')
        expected_command = page.locator('.command-block pre code').first.inner_text()
        page.locator('.copy-command').first.click()
        page.wait_for_function("document.querySelector('.copy-feedback').textContent==='Copied'")
        assert expected_command == page.evaluate('navigator.clipboard.readText()')
        page.goto(base+'/build/cards/')
        page.locator('.card-tabs').get_by_role('link',name='Satochip',exact=True).click()
        page.wait_for_url('**/build/cards/satochip/#card-workflow')
        assert 'initialize and export' in page.locator('#card-workflow h3').inner_text()
        page.locator('.card-tabs').get_by_role('link',name='DIY JavaCard',exact=True).click()
        page.wait_for_url('**/build/cards/diy/#card-workflow')
        assert 'install an applet' in page.locator('#card-workflow h3').inner_text()
        if width==390:
            page.get_by_role('button',name='Toggle navigation').click()
            page.locator('#mobile-nav').get_by_role('link',name='Build guides',exact=True).click()
            page.wait_for_url('**/guides/')
            assert not page.locator('#mobile-nav').is_visible()
        page.goto(base+'/guides/')
        assert page.locator('.guide-steps a').count()==5
        assert page.locator('[data-guide]:visible').count()==0
        page.screenshot(path=str(artifacts/f'guides-{width}.png'), full_page=True)
        page.locator('.guide-steps a').first.click()
        page.wait_for_url('**/build/pcb/')
        for number, slug in enumerate(('assemble', 'case', 'test', 'microsd'), start=2):
            page.locator('.guide-next').click()
            page.wait_for_url(f'**/guides/{slug}/')
            assert f'Step {number} of 5' in page.locator('.article-meta').inner_text()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), slug
            for img in page.locator('article img').all():
                img.evaluate('(img) => img.decode()')
            page.screenshot(path=str(artifacts/f'{slug}-{width}.png'), full_page=True)
            if slug == 'test':
                qr = page.locator('article img[src$="pico-test-qr.svg"]')
                qr.screenshot(path=str(artifacts/f'scan-qr-{width}.png'))
        assert 'full-pico-sd.img' in page.locator('article').inner_text()
        assert page.locator('article pre').evaluate_all('(blocks) => blocks.every(el => el.scrollWidth <= el.clientWidth)')
        page.locator('.guide-next').click()
        page.wait_for_url('**/guides/appendix/')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.locator('#query').fill('J601')
        page.locator('[data-guide=full-size-pico-errata]').wait_for()
        page.wait_for_function("document.querySelector('[data-search-summary]').innerText.includes('matching')")
        assert page.locator('[data-guide=full-size-pico-errata]').is_visible()
        page.locator('#query').fill('')
        assert page.locator('nav[aria-label="Appendix topics"]').is_visible()
        page.goto(base+'/guides/')
        page.locator('#query').fill('C2883777')
        page.locator('#results [data-guide=pcb]').wait_for()
        assert page.locator('#results [data-guide=pcb]').get_attribute('href') == '/build/pcb/'
        page.locator('#query').fill('SEC1210')
        page.wait_for_function("document.querySelector('[data-search-summary]').innerText.includes('matching')")
        page.locator('#results').get_by_role('link').filter(has_text='Cards & the Linux reader').click()
        page.wait_for_url('**/guides/smartcards/')
        assert page.locator('h1').inner_text().startswith('Smartcards')
        applet_guide(page, width)
        page.goto(base+'/guides/memory-threads/')
        assert 'Memory and threads' in page.locator('h1').inner_text()
        assert '13.7 MiB' in page.locator('article').inner_text()
        assert '112.5 KiB' in page.locator('article').inner_text()
        for image in page.locator('article img').all():
            image.scroll_into_view_if_needed()
            image.evaluate('(img) => img.decode()')
            assert image.evaluate('(img) => img.naturalWidth > 0')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Memory guide overflows'
        page.screenshot(path=str(artifacts/f'memory-threads-{width}.png'), full_page=True)
        page.goto(base+'/guides/firmware-status/')
        article = page.locator('article')
        assert 'lvgl-dev.cb6170a37a5a' in article.inner_text()
        assert '11,012 KiB' in article.inner_text()
        assert '240×240' in article.inner_text() and '2.8-inch' in article.inner_text()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Firmware guide overflows'
        page.get_by_role('link',name='flash checklist',exact=True).click()
        page.wait_for_url('**/build/flash/')
        page.goto(base+'/guides/firmware-status/')
        page.screenshot(path=str(artifacts/f'firmware-{width}.png'), full_page=True)
        page.goto(base+'/guides/lcd-module/')
        assert '2.8-inch' in page.locator('h1').inner_text()
        for image in page.locator('main img').all():
            assert image.evaluate('(img) => img.complete && img.naturalWidth > 0')
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Module guide overflows'
        page.screenshot(path=str(artifacts/f'modular-{width}.png'), full_page=True)
        page.goto(base+'/downloads/')
        with page.expect_download() as download:
            page.get_by_role('link', name='Earlier Mini order kit').click()
        target = artifacts/f'modular-order-{width}.zip'
        download.value.save_as(target)
        with ZipFile(target) as archive:
            bom = list(csv.DictReader(io.StringIO(archive.read('bom-jlcpcb.csv').decode())))
            assert len(bom)==18 and sum(len(row['Designator'].split(',')) for row in bom)==44
        assert not errors, errors
        context.close()
    context = browser.new_context(java_script_enabled=False,viewport={'width':390,'height':844})
    page = context.new_page()
    page.goto(base+'/guides/')
    assert page.locator('.guide-steps a').count()==5
    page.locator('.guide-library a').click()
    page.locator('[data-guide=full-size-pico-errata]').click()
    assert 'PCB-003' in page.locator('article').inner_text()
    page.goto(base+'/guides/appendix/')
    for slug in slugs[1:]:
        assert page.locator(f'#tools a[href="/build/{slug}/"]').count()==1
    page.locator('#tools a[href="/build/parts/"]').click()
    assert page.locator('#parts-results tbody tr').count()==18
    assert page.locator('#parts-results .system-part').count()==16
    assert 'C28323' in page.locator('#parts-results').inner_text()
    assert 'Filtering and quantity calculations need JavaScript' in page.locator('noscript').inner_text()
    page.goto(base+'/guides/smartcard-applets/')
    assert page.locator('.applet-panels > section:visible').count() == 4
    assert page.locator('[data-preview=ocean]').get_attribute('href').startswith('/static/applets/ocean.mp4')
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.goto(base+'/build/cards/diy/')
    assert 'install an applet' in page.locator('#card-workflow h3').inner_text()
    assert not page.locator('.copy-command').is_visible() if page.locator('.copy-command').count() else True
    page.goto(base+'/guides/firmware-status/')
    assert 'lvgl-dev.cb6170a37a5a' in page.locator('article').inner_text()
    page.get_by_role('link',name='flash checklist',exact=True).click()
    page.wait_for_url('**/build/flash/')
    context.close()
    browser.close()
print('Passed six static task journeys, downloads, browser-local BOM quantities/search, copy, checklist persistence, static card routes, the applet guide and previews, mobile navigation, guide search and no-JS content.')
