"""Render the explicit public content into an ordinary static document root."""
import json
import hashlib
from pathlib import Path
import shutil
import sys
from xml.sax.saxutils import escape

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup
from markdown import markdown

SITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SITE))
from knowledge.catalog import APPENDIX, BUILD_ARTICLES, GUIDES
from knowledge import workflows

OUT = SITE/'dist'
if OUT.exists():
    shutil.rmtree(OUT)
OUT.mkdir()
shutil.copytree(SITE/'public', OUT/'files')
shutil.copytree(SITE/'static', OUT/'static')
env = Environment(loader=FileSystemLoader(SITE/'templates'), autoescape=select_autoescape(['html','svg']))
env.filters['pluralize'] = lambda count: '' if count == 1 else 's'
version = workflows.load('site-version')
talk_asset_revision = hashlib.sha256((SITE/'static/css/talk.css').read_bytes() + (SITE/'static/js/talk.js').read_bytes()).hexdigest()[:12]
common = dict(talk_asset_revision=talk_asset_revision, site_version=version['version'], site_revision=version['revision'][:7],
              site_dirty=version['dirty'], site_revision_url='https://github.com/lightningspore/shieldsigner-dev/commit/'+version['revision'])
paths = []

def render(url, template, /, **context):
    target = OUT/url.lstrip('/')/'index.html'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(env.get_template(template).render(**common, page_path=url, **context))
    paths.append(url)

assets=workflows.load('enclosure-assets')
enclosure = dict(enclosure_files=[{**a,'href':f"/files/{a['name']}?v={a['sha256'][:12]}"} for a in assets['assets']],
                enclosure_models={a['name'].removeprefix('shieldsigner-enclosure-').removesuffix('.glb'):f"/files/{a['name']}?v={a['sha256'][:12]}" for a in assets['assets'] if a['name'].endswith('.glb')})
fit=workflows.load('fit-assets')
enclosure['fit_files']=[{**a,'href':f"/files/{a['name']}?v={a['sha256'][:12]}"} for a in fit['assets']]
enclosure['fit_models']={a['name']:f"/files/{a['name']}?v={a['sha256'][:12]}" for a in fit['assets']}
full_pinout=json.loads((SITE/'public/variants/full-size-pico/web-pinout.json').read_text())
pinout=json.loads((SITE/'public/docs/luckfox-mini-pinout.json').read_text())
(OUT/'static/pinouts').mkdir(exist_ok=True)
for revision in ['released','candidate']:
    (OUT/f'static/pinouts/luckfox-mini-{revision}.svg').write_text(env.get_template('knowledge/luckfox-pinout.svg').render(pinout=pinout,revision=revision))
(OUT/'static/pinouts/luckfox-full-size.svg').write_text(env.get_template('knowledge/full-pico-pinout.svg').render(full_pinout=full_pinout))
guides = []
search = {}
for slug, source, category, title, description in GUIDES:
    body=(SITE/'content'/f'{slug}.md').read_text()
    guides.append(dict(slug=slug,url=f"/guides/{slug}/",source=source,category=category,title=title,description=description))
    search[slug]=(title+' '+description+' '+body).casefold()
by_slug = {g['slug']: g for g in guides}
tasks = workflows.tasks()
order = next(task for task in tasks if task['slug'] == 'pcb')
order_guide = dict(slug='pcb', url='/build/pcb/', title=order['title'], description=order['summary'])
steps = [order_guide, *(by_slug[slug] for slug in BUILD_ARTICLES)]
legacy = []
for task in tasks:
    slug = task['slug']
    search[slug] = json.dumps(task, ensure_ascii=False).casefold()
    if slug != 'pcb':
        legacy.append(dict(slug=slug, url=f'/build/{slug}/', title='Earlier workflow · '+task['title']))
legacy.append(dict(slug='costs', url='/costs/', title='Earlier Mini cost estimate'))
search['costs'] = 'earlier mini cost estimate price parts budget'
topics = [dict(id=key, title=title, entries=[by_slug[slug] for slug in slugs])
          for key, title, slugs in APPENDIX]
topic_by_slug = {g['slug']: topic for topic in topics for g in topic['entries']}
assert sorted(by_slug) == sorted(list(BUILD_ARTICLES) + [s for _, _, slugs in APPENDIX for s in slugs]), 'Each guide must have one home'
topics.append(dict(id='tools', title='Earlier checklists and tools', entries=legacy))
render('/', 'knowledge/home.html', steps=steps, **enclosure)
render('/simulator/', 'knowledge/simulator.html', title='Simulator',
       description='Try the ShieldSigner LCD, buttons and simulated camera with public SeedQR, animated PSBT and text samples.')
talk=json.loads((SITE/'knowledge/talk.json').read_text())
assert len({s['id'] for s in talk['slides']})==len(talk['slides']), 'Duplicate talk section IDs'
render('/talk/', 'knowledge/talk.html', talk=talk, **enclosure,
       title=talk['title'], description='An illustrated build story: multivendor multisig, AI-assisted PCB design, code-defined mechanical models and the ShieldSigner firmware.')
# Costs are rendered directly from the reviewed pricing snapshots.
budget=json.loads((SITE.parent/'variants/lcd-module-2.8/self-assembly/first-article-budget.json').read_text())
modules=json.loads((SITE.parent/'variants/lcd-module-2.8/self-assembly/system-pricing-current.json').read_text())
colors=['#c5ed78','#8ac8e8','#d7a5e5','#edba78','#91a28a','#e78e92']
rows=[dict(label='PCB electronic parts', amount=float(budget['scenarios'][0]['partsSubtotalUSD']))]
for item in modules['items']:
    rows.append(dict(label={'lcd':'LCD module','luckfox':'Luckfox Mini A','camera':'Camera'}[item['id']],amount=float(item['unitUSD'])))
rows += [dict(label='Five bare PCBs · lead-free HASL',amount=10.80),dict(label='Estimated PCB shipping',amount=9.77)]
total=round(sum(row['amount'] for row in rows),2)
offset=0
for row,color in zip(rows,colors):
    row.update(color=color,percent=row['amount']/total*100,offset=offset)
    offset += row['percent']
render('/costs/','knowledge/costs.html',title='Earlier Mini costs',description='Historical price breakdown for the earlier Mini carrier.',cost_rows=rows,cost_total=total,budget=budget)
render('/guides/', 'knowledge/guides.html', steps=steps, guides=[order_guide, *guides, *legacy], title='Build guides',
       description='Order a PCB, assemble the board and case, test the device and build the microSD card image.')
render('/guides/appendix/', 'knowledge/appendix.html', topics=topics, title='Appendix',
       description='Find pinouts, bench results, datasheets, software notes and earlier ShieldSigner boards.')
for guide in guides:
    html=markdown((SITE/'content'/f"{guide['slug']}.md").read_text(), extensions=['extra','sane_lists','toc'])
    context={**guide, 'body': Markup(html), 'steps': steps, 'topic': topic_by_slug.get(guide['slug'])}
    if guide['slug'] == 'smartcard-applets':
        # The first four Markdown sections are also readable as an ordinary
        # guide in the repository and with scripting disabled in the browser.
        lead, *sections, article = html.split('<h2', 5)
        applets = []
        for key, section in zip(('seedkeeper', 'satochip', 'cinema', 'gallery'), sections, strict=True):
            heading, content = section.split('</h2>', 1)
            prefix = f' id="{key}">'
            if not heading.startswith(prefix):
                raise ValueError(f'Expected an applet section for {key}')
            applets.append(dict(key=key, title=heading.removeprefix(prefix), content=Markup(content)))
        context.update(lead=Markup(lead), applets=applets, body=Markup('<h2' + article))
        render(guide['url'], 'knowledge/applets.html', **context)
        continue
    if guide in steps:
        number = steps.index(guide) + 1
        context.update(number=number, following=steps[number] if number < len(steps) else None)
    if guide['slug']=='luckfox-pinout':
        lead, section=html.split('<h2',1)
        context.update(lead=Markup(lead),body=Markup('<h2'+section),pinout=pinout)
    if guide['slug']=='full-size-pico-pinout':
        lead,section=html.split('<h2',1)
        context.update(lead=Markup(lead),body=Markup('<h2'+section),full_pinout=full_pinout)
    if guide['slug']=='enclosure':
        lead, section=html.split('<h2',1)
        context.update(lead=Markup(lead), body=Markup('<h2'+section), **enclosure)
    render(f"/guides/{guide['slug']}/",'knowledge/detail.html',**context)

def task_context(task):
    context=dict(task=task, tasks=tasks, title=task['title'],description=task['summary'],
                 next_task=next((t for t in tasks if t['slug']==task.get('next')),None))
    if task['slug']=='pcb': context.update(build_guides=steps, checked_at=task['checkedAt'])
    if task['slug']=='parts':
        # Complete static tables remain readable when scripting is unavailable.
        context.update(workflows.shopping({'scope':'all'}))
        context['part_variants']={v:Markup(env.get_template('knowledge/parts-results.html').render(**workflows.shopping({'variant':v,'scope':'all'}))) for v in ['modular','standard']}
    return context

for task in tasks:
    context=task_context(task)
    if task['slug']=='cards':
        flows=workflows.load('card-workflows')
        for card, flow in flows.items():
            render(f'/build/cards/{card}/','knowledge/workflow.html',**context,card=card,card_flow=flow)
        context.update(card='seedkeeper', card_flow=flows['seedkeeper'])
    render(f"/build/{task['slug']}/",'knowledge/workflow.html',**context)

files=json.loads((SITE/'public/manifest.json').read_text())
primary={'shieldsigner-jlcpcb-order.zip','shieldsigner-carrier-gerbers.zip','shieldsigner-luckfox-kicad.zip','schematic.pdf'}
render('/downloads/','knowledge/downloads.html', files=files, primary_files=[p for p in files if p['name'] in primary],
       modular_version=json.loads((SITE.parent/'assets/modular-downloads.json').read_text())['release'].removeprefix('pill-preview-'),
       enclosure_version=assets['version'], fit_version=fit['version'], fit_files=enclosure['fit_files'],
       modular_files=[p for p in files if p['name'].startswith('shieldsigner-modular-')],
       enclosure_files=[p for p in files if p['name'].startswith('shieldsigner-enclosure-')],
       pdfs=[p for p in files if p['name'].startswith('reference/pdfs/')],
       title='Board files & sources', description='Native KiCad files, manufacturing review outputs and saved datasheets.')
(OUT/'static/guide-search.json').write_text(json.dumps(search)+'\n')
(OUT/'healthz').write_text(json.dumps(dict(status='ok',hosting='static',guides=len(guides),tasks=len(workflows.tasks()),version=version['version'],revision=version['revision'][:7]))+'\n')
(OUT/'robots.txt').write_text('User-agent: *\nAllow: /\nSitemap: https://shieldsigner.dev/sitemap.xml\n')
(OUT/'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+''.join(f'<url><loc>https://shieldsigner.dev{escape(p)}</loc></url>' for p in paths)+'</urlset>')
(OUT/'404.html').write_text(env.get_template('knowledge/not-found.html').render(**common,page_path='/404.html',title='Page not found'))
print(f'Static site: {len(paths)} HTML routes, {len(files)} downloadable files → {OUT}')
