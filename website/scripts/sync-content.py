"""Package explicit public docs/assets; never copy private ingestion or research data."""
import urllib.request
import csv
from zipfile import ZipFile, ZIP_DEFLATED
import runpy
import subprocess
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "website"
sys.path.insert(0, str(SITE))
from knowledge.catalog import GUIDES
subprocess.run([sys.executable,str(ROOT/'scripts/audit-pinout-diagram.py')],check=True,stdout=subprocess.DEVNULL)
content = SITE / "content"
public = SITE / "public"
for directory in [content, public]:
    if directory.exists(): shutil.rmtree(directory)
    directory.mkdir()
url_map = {str((ROOT / source).resolve()): f"/guides/{slug}/" for slug, source, *_ in GUIDES}
files = ["docs/pico-test-qr.svg", "assets/talk/tscircuit/assembly-3d.png", "assets/talk/tscircuit/pcb-bottom.png", "assets/branding/denver-space-silkscreen.svg", "reverse-engineering/rkaiq/memory/python-deep-2026-10-29/allocations.png", "reverse-engineering/rkaiq/memory/python-deep-2026-10-29/summary.json", "reverse-engineering/rkaiq/memory/memory-packed-image-1200.png", "reverse-engineering/rkaiq/memory/gui-packed-image-1200-result.json", *(f"reference/pdfs/{p.name}" for p in sorted((ROOT / "reference/pdfs").glob("*.pdf"))),
*(f"datasheets/{p.name}" for p in sorted((ROOT/"datasheets").glob("*")) if p.suffix in {".pdf",".md",".json"}), "docs/luckfox-mini-pinout.json", "docs/luckfox-pinout-check.json", "docs/workflows.json", "docs/system-parts.json", "docs/card-workflows.json", "docs/os-build-benchmark.json", "docs/pdf-references.json", "docs/drc-assembly-exceptions.json",
"baremetal/docs/images/smartcard-menu.png", "baremetal/docs/images/smartcard-seedkeeper.png",
"baremetal/docs/images/smartcard-satochip.png", "baremetal/image-card/moon.png",
"enclosure/previews/assembled.png", "enclosure/previews/exploded.png",
"manufacturing/jlcpcb/bom-carrier-jlcpcb.csv", "manufacturing/jlcpcb/cpl-carrier-jlcpcb.csv"]
# Hardware-only review bundle produced by review:build; no firmware/private archives.
for name in ["shieldsigner-luckfox-kicad.zip", "shieldsigner-carrier-gerbers.zip", "pcb-top.svg", "pcb-bottom.svg", "schematic.pdf"]:
    source = ROOT / "dist/standard-fpc" / name
    if not source.exists() and name in {'shieldsigner-carrier-gerbers.zip','shieldsigner-luckfox-kicad.zip','schematic.pdf'}:
        artifact = next(a for a in json.loads((ROOT/'assets/downloads.json').read_text())['assets'] if a['name']==name)
        cache = ROOT/'.tools/website-downloads'/artifact['sha256']/name
        if not cache.exists():
            cache.parent.mkdir(parents=True,exist_ok=True)
            request=urllib.request.Request(artifact['url'],headers={'User-Agent':'ShieldSigner-content-builder'})
            with urllib.request.urlopen(request,timeout=60) as response: payload=response.read()
            if hashlib.sha256(payload).hexdigest()!=artifact['sha256']: raise ValueError('Release asset checksum mismatch: '+name)
            cache.write_bytes(payload)
        if hashlib.sha256(cache.read_bytes()).hexdigest()!=artifact['sha256']: raise ValueError('Cached release asset changed: '+name)
        source=cache
    if not source.exists() and name.endswith(".svg"):
        source = ROOT / "assets" / name
    if source.exists():
        shutil.copyfile(source, public / name)
        url_map[str(source.resolve())] = f"/files/{name}"
for name in files:
    source = ROOT / name
    if not source.is_file(): raise RuntimeError(f"Missing public asset: {name}")
    target = public / name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    url_map[str(source.resolve())] = f"/files/{name}"
# Native files are downloadable individually, preserving hierarchy/library assets.
for source in (ROOT / "kicad").rglob("*"):
    if source.is_file() and source.suffix in {".kicad_pcb", ".kicad_sch", ".kicad_pro", ".kicad_sym", ".kicad_mod"} or source.is_file() and source.name in {"fp-lib-table", "sym-lib-table"}:
        name = str(source.relative_to(ROOT))
        target = public / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        url_map[str(source.resolve())] = f"/files/{name}"
# Explicit separate-variant allowlist; never mix its BOM/files into the standard order kit.
variant = ROOT / "variants/lcd-module-2.8"
for source in variant.rglob("*"):
    if source.is_file() and (source.suffix in {".kicad_pcb", ".kicad_sch", ".kicad_pro", ".kicad_sym", ".kicad_mod", ".svg", ".json", ".csv", ".md", ".png", ".step"} or source.name in {"fp-lib-table", "sym-lib-table"}):
        name = str(source.relative_to(ROOT))
        target = public / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        url_map[str(source.resolve())] = f"/files/{name}" + (f"?v={hashlib.sha256(source.read_bytes()).hexdigest()[:12]}" if source.suffix == '.png' else '')
# Keep old direct project links usable; the primary public project is /files/kicad/.
for source in (ROOT/'kicad').rglob('*'):
    if source.is_file() and (source.suffix in {'.kicad_pcb','.kicad_sch','.kicad_pro','.kicad_sym','.kicad_mod'} or source.name in {'fp-lib-table','sym-lib-table'}):
        target=public/'variants/lcd-module-2.8/kicad'/source.relative_to(ROOT/'kicad')
        target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
# Release-pinned modular outputs remain reproducible in a fresh public checkout.
modular_manifest = json.loads((ROOT / "assets/modular-downloads.json").read_text())
board = ROOT / "variants/lcd-module-2.8/kicad/SeedSigner-Plus-smartcard-pico.kicad_pcb"
# Mini downloads are a frozen, checksum-pinned earlier release. The current
# full-size prototype has its own board-bound allowlist below.
for artifact in modular_manifest["assets"]:
    source = ROOT / "dist/lcd-module-2.8" / artifact["name"]
    if not source.exists() or hashlib.sha256(source.read_bytes()).hexdigest()!=artifact["sha256"]:
        source = ROOT / ".tools/website-downloads" / artifact["sha256"] / artifact["name"]
        if not source.exists():
            source.parent.mkdir(parents=True, exist_ok=True)
            request = urllib.request.Request(artifact["url"], headers={"User-Agent":"ShieldSigner-content-builder"})
            with urllib.request.urlopen(request, timeout=60) as response: payload=response.read()
            if hashlib.sha256(payload).hexdigest()!=artifact["sha256"]: raise ValueError("Modular asset checksum mismatch")
            source.write_bytes(payload)
    if hashlib.sha256(source.read_bytes()).hexdigest()!=artifact["sha256"]: raise ValueError("Modular asset changed: "+artifact["name"])
    shutil.copyfile(source, public / artifact["name"])
# Earlier Mini native files must match the same frozen release as its order kit.
with ZipFile(public/'shieldsigner-modular-kicad.zip') as archive:
    native_name='kicad/SeedSigner-Plus-smartcard-pico.kicad_pcb'
    assert hashlib.sha256(archive.read(native_name)).hexdigest()==modular_manifest['boardSha256']
    for name in archive.namelist():
        if not name.startswith('kicad/') or name.endswith('/') or '..' in Path(name).parts:continue
        if Path(name).suffix not in {'.kicad_pcb','.kicad_sch','.kicad_pro','.kicad_mod','.kicad_sym'} and Path(name).name not in {'fp-lib-table','sym-lib-table'}:continue
        for destination in [public/name,public/'variants/lcd-module-2.8'/name]:
            destination.parent.mkdir(parents=True,exist_ok=True);destination.write_bytes(archive.read(name))
# Full-size Pico: explicit public assets only, bound to the actual ordered PCB.
full=ROOT/'variants/full-size-pico'
full_files=['README.md','j601-review.svg','PINOUT-REVIEW.md','pinout-review.json','web-pinout.json','source.json','audit.json',
    'assembly.glb','assembly-back.png','assembly-plus.png','board-top.png','board-bottom.png','pcb-top.svg','pcb-bottom.svg',
    'reference/pinout.jpg','reference/plus-pinout.jpg','reference/Luckfox-Pico.pdf','reference/Luckfox-Pico-Plus.pdf',
    'reference/Waveshare-2inch-LCD-Module-Schematic.pdf','reference/Waveshare-2inch-LCD-Module-Dimensions.jpg',
    'reference/Waveshare-2inch-LCD-Module-Rear.jpg','reference/Waveshare-2inch-LCD-Module-Sources.json',
    'manufacturing/ORDER.md','reference/XKB-X6511WVS-series.pdf','reference/Harwin-M20-782.pdf',
    'manufacturing/bom-jlcpcb.csv','manufacturing/cpl-jlcpcb.csv','manufacturing/shieldsigner-full-pico-schematic.pdf']
full_sha=hashlib.sha256((full/'kicad/SeedSigner-Plus-smartcard-pico.kicad_pcb').read_bytes()).hexdigest()
for report in ['audit.json','pinout-review.json','web-pinout.json','manufacturing/manifest.json']:
    assert json.loads((full/report).read_text())['boardSha256']==full_sha,'Stale full-size Pico review: '+report
web_manifest=json.loads((full/'web-assets.json').read_text())
assert web_manifest['boardSha256']==full_sha
for name in full_files:
    source=full/name
    assert hashlib.sha256(source.read_bytes()).hexdigest()==web_manifest['files'][name],name
    destination=public/'variants/full-size-pico'/name
    destination.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,destination)
    url_map.setdefault(str(source.resolve()), '/files/variants/full-size-pico/'+name)
kit=full/'manufacturing/shieldsigner-full-pico-prototype-10.zip'
assert hashlib.sha256(kit.read_bytes()).hexdigest()==web_manifest['files']['manufacturing/'+kit.name]
with ZipFile(kit) as archive:
    assert json.loads(archive.read('provenance/audit.json'))['boardSha256']==full_sha
    # Use only these reviewed drawings from the hash-checked ten-board kit.
    for name in ('assembly-factory-front.png', 'header-assembly.png'):
        source = full/'manufacturing'/name
        drawing = archive.read(name)
        assert source.read_bytes() == drawing, name
        (public/'variants/full-size-pico/manufacturing'/name).write_bytes(drawing)
        url_map[str(source.resolve())] = '/files/variants/full-size-pico/manufacturing/'+name
shutil.copyfile(kit,public/kit.name)
# Enclosure and carrier are versioned separately; their manifests must target the same PCB.
enclosure_manifest=json.loads((ROOT/'assets/enclosure-downloads.json').read_text())
assert modular_manifest['boardSha256']==enclosure_manifest['boardSha256'],'Earlier Mini case targets another release'
assert hashlib.sha256((ROOT/'enclosure/case.scad').read_bytes()).hexdigest()==enclosure_manifest['scadSha256'],'Rebuild case release after changing geometry'
for artifact in enclosure_manifest['assets']:
    source=ROOT/'dist/enclosure'/artifact['name']
    if not source.exists():
        source=ROOT/'.tools/website-downloads'/artifact['sha256']/artifact['name']
        if not source.exists():
            source.parent.mkdir(parents=True,exist_ok=True)
            request=urllib.request.Request(artifact['url'],headers={'User-Agent':'ShieldSigner-content-builder'})
            with urllib.request.urlopen(request,timeout=60) as response:payload=response.read()
            if hashlib.sha256(payload).hexdigest()!=artifact['sha256']:raise ValueError('Enclosure download checksum mismatch')
            source.write_bytes(payload)
    assert hashlib.sha256(source.read_bytes()).hexdigest()==artifact['sha256'],'Enclosure asset changed: '+artifact['name']
    shutil.copyfile(source,public/artifact['name'])
shutil.copyfile(ROOT/'assets/enclosure-downloads.json',content/'enclosure-assets.json')
# Case-aligned PCB fit assets have independent release provenance.
fit_manifest=json.loads((ROOT/'assets/fit-downloads.json').read_text())
assert fit_manifest['boardSha256']==modular_manifest['boardSha256']
assert fit_manifest['scadSha256']==enclosure_manifest['scadSha256']
assert fit_manifest['sourceStepSha256']==next(a['sha256'] for a in modular_manifest['assets'] if a['name'].endswith('assembly.step'))
for artifact in fit_manifest['assets']:
    source=ROOT/'dist/fit'/artifact['name']
    if not source.exists():
        source=ROOT/'.tools/website-downloads'/artifact['sha256']/artifact['name']
        if not source.exists():
            source.parent.mkdir(parents=True,exist_ok=True)
            request=urllib.request.Request(artifact['url'],headers={'User-Agent':'ShieldSigner-content-builder'})
            with urllib.request.urlopen(request,timeout=60) as response:payload=response.read()
            assert hashlib.sha256(payload).hexdigest()==artifact['sha256']
            source.write_bytes(payload)
    assert hashlib.sha256(source.read_bytes()).hexdigest()==artifact['sha256']
    shutil.copyfile(source,public/artifact['name'])
shutil.copyfile(ROOT/'assets/fit-downloads.json',content/'fit-assets.json')
repo_url = "https://github.com/lightningspore/shieldsigner-dev/tree/main/"
for slug, name, *_ in GUIDES:
    source = ROOT / name
    def link(match):
        label, dest = match.groups()
        label = re.sub(r"\[([^\[\]]+)\]\(([^)]+)\)", link, label)
        if re.match(r"^(?:https?://|mailto:|#|/)", dest): return match.group(0)
        dest_path, sep, anchor = dest.partition("#")
        resolved = str((source.parent / dest_path).resolve())
        url = url_map.get(resolved)
        if url is None:
            try: relative = str(Path(resolved).relative_to(ROOT))
            except ValueError: return f"[{label}](https://github.com/lightningspore/shieldsigner-dev)"
            url = repo_url + relative
        return f"[{label}]({url}{'#' + anchor if sep else ''})"
    text = re.sub(r"\[((?:!\[[^\]]*\]\([^)]*\)|[^\[\]])+)\]\(([^)]+)\)", link, source.read_text())
    # Local operator/server details do not belong on the public project site.
    text = re.sub(r"(?:192\.168\.\d+\.\d+|100\.(?:\d+\.){2}\d+)", "private-host", text)
    text = re.sub(r"[a-zA-Z0-9-]+\.tail[a-zA-Z0-9]+\.ts\.net", "private-tailnet-host", text)
    text = re.sub(r"http://(?:localhost|127\.0\.0\.1):\d+[^\s)]*", "/downloads/", text)
    (content / f"{slug}.md").write_text(text)
version=json.loads((SITE/'version.json').read_text())
version['revision']=subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True).strip()
version['dirty']=bool(subprocess.check_output(['git','-C',str(ROOT),'status','--porcelain'],text=True).strip())
(content/'site-version.json').write_text(json.dumps(version,indent=2)+'\n')
# The task interface consumes authoritative data packaged into the same release.
for name in ['workflows', 'system-parts', 'card-workflows']:
    shutil.copyfile(ROOT / 'docs' / f'{name}.json', content / f'{name}.json')
values=runpy.run_path(str(ROOT/'scripts/part-values.py'))
rows = []
with (ROOT / 'manufacturing/jlcpcb/bom-carrier-jlcpcb.csv').open() as file:
    bom = list(csv.DictReader(file))
catalog = {p['code']: p for p in json.loads((ROOT/'docs/jlc-catalog.json').read_text())['parts']}
for row in bom:
    code = row['LCSC Part #']; part = catalog[code]
    rows.append({'refs': row['Designator'], 'qty': len(row['Designator'].split(',')), 'code': code,
                 'value': values['nominal'](row['Comment'].split(';')[0],row['Designator'].split(',')),
                 'ratings': values['ratings'](part,row['Designator'].split(',')), 'mpn': part['componentModelEn'],
                 'manufacturer': part['componentBrandEn'], 'package': row['Footprint'],
                 'source': part['url'], 'checkedAt': part['checkedAt'][:10],
                 'library': 'Basic' if part['componentLibraryType']=='base' else 'Extended'})
assert len(rows)==21 and sum(r['qty'] for r in rows)==43
caps = next(r for r in rows if r['code']=='C28323')
assert {'C602','C603','C604'}==set(caps['refs'].split(',')), '1 uF BOM correction missing'
(content/'carrier-parts.json').write_text(json.dumps(rows,indent=2)+'\n')
modular_catalog = {p['code']: p for p in json.loads((variant/'jlc-catalog.json').read_text())['parts']}
modular_rows = []
with (variant/'manufacturing/bom-jlcpcb.csv').open() as file:
    for row in csv.DictReader(file):
        code = row['LCSC Part #']; part = modular_catalog[code]; refs = row['Designator'].split(',')
        modular_rows.append({'refs':row['Designator'], 'qty':len(refs), 'code':code,
            'value':row['Comment'].split(';')[0], 'ratings':values['ratings'](part,refs),
            'mpn':part['componentModelEn'], 'manufacturer':part['componentBrandEn'],
            'package':row['Footprint'], 'source':part['url'], 'checkedAt':part['checkedAt'][:10],
            'library':'Basic' if part['componentLibraryType']=='base' else 'Extended'})
assert len(modular_rows)==18 and sum(p['qty'] for p in modular_rows)==44
(content/'modular-carrier-parts.json').write_text(json.dumps(modular_rows,indent=2)+'\n')
shutil.copyfile(variant/'system-parts.json', content/'modular-system-parts.json')
mechanics = json.loads((variant/'mechanical.json').read_text())
(content/'modular-pcb-spec.json').write_text(json.dumps({'width':mechanics['board']['width'],
    'height':mechanics['board']['height'], 'thickness':1.6, 'layers':4,
    'boardSha256':modular_manifest['boardSha256']},indent=2)+'\n')
readiness = json.loads((ROOT/'manufacturing/jlcpcb/readiness.json').read_text())
board_sha = hashlib.sha256((ROOT/'variants/standard-fpc/kicad/SeedSigner-Plus-smartcard-pico.kicad_pcb').read_bytes()).hexdigest()
# The historical release predates the vendored 3D-model path migration.
# Prove byte-for-byte identity apart from that single model URI before reusing
# its fabrication kit; geometry, model transforms and all other settings match.
with ZipFile(public/'shieldsigner-luckfox-kicad.zip') as archive:
    released_board=archive.read('kicad/SeedSigner-Plus-smartcard-pico.kicad_pcb')
assert hashlib.sha256(released_board).hexdigest()==readiness['boardSha256'], 'Historical release/readiness mismatch'
current_board=(ROOT/'variants/standard-fpc/kicad/SeedSigner-Plus-smartcard-pico.kicad_pcb').read_bytes()
model_uri=rb'(?m)^(\s*\(model )"[^"\n]*Luckfox(?: Pico Mini|\-Pico\-Mini)\.step"'
assert len(re.findall(model_uri,released_board))==len(re.findall(model_uri,current_board))==1
assert re.sub(model_uri,rb'\1"Luckfox-Pico-Mini.step"',released_board)==re.sub(model_uri,rb'\1"Luckfox-Pico-Mini.step"',current_board), 'Historical fabrication geometry changed; publish a matching kit'
geometry=json.loads((ROOT/'src/generated/reference-board.json').read_text())
assert geometry['source']['sha256']==board_sha, 'Regenerate geometry before publishing'
(content/'pcb-spec.json').write_text(json.dumps({'width':round(geometry['width'],2),'height':round(geometry['height'],2),'thickness':1.6,'layers':2,'boardSha256':board_sha},indent=2)+'\n')
order_files = ['shieldsigner-carrier-gerbers.zip', 'manufacturing/jlcpcb/bom-carrier-jlcpcb.csv', 'manufacturing/jlcpcb/cpl-carrier-jlcpcb.csv']
if all((public/name).is_file() for name in order_files):
    with ZipFile(public/'shieldsigner-jlcpcb-order.zip','w',ZIP_DEFLATED) as bundle:
        for name in order_files: bundle.write(public/name,arcname=Path(name).name)
        bundle.writestr('README.txt','ShieldSigner carrier WITHOUT Luckfox: upload Gerber ZIP, then BOM/CPL for PCBA.\n43 fitted pieces / 21 catalog lines. J302, R404 and R408 DNP.\nC603/C604 are 1 uF C28323. UR2 reader config required.\nReview only: paste/rotation/LCD/enclosure/bench qualification pending.\n')
        bundle.writestr('manifest.json',json.dumps({'boardSha256':board_sha,'releaseStatus':'review_only','files':[{'name':name,'sha256':hashlib.sha256((public/name).read_bytes()).hexdigest()} for name in order_files]},indent=2))
manifest = [{"name": str(p.relative_to(public)), "size": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(public.rglob("*")) if p.is_file()]
(public / "manifest.json").write_text(json.dumps(manifest, indent=2)+"\n")
print(f"Published allowlist: {len(GUIDES)} guides, {len(manifest)} public files; no private Telegram/session data.")
