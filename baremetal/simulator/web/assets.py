# SPDX-License-Identifier: MIT
"""Check the build receipt without requiring any native compiler or private cache."""

from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
WEB = ROOT / 'website/static/simulator'
RECEIPT = Path(__file__).resolve().with_name('assets.json')
INPUTS = (
    'app/**/*.py',
    'app/LICENSE.*',
    'micropython/*.h',
    'micropython/mod*.c',
    'micropython/manifest.py',
    'micropython/LICENSE.upstream',
    'patches/landscape.patch',
    'tools/build_ui.py',
    'tools/freeze_manifest.py',
    'src/hash_runtime.rs',
    'src/unicode_runtime.rs',
    'src/rgb565.rs',
    'src/isp_copy.rs',
    'hash-core/src/*.rs',
    'hash-core/Cargo.toml',
    'ui/*.h',
    'ui/bridge.cpp',
    'qr/bridge.cpp',
    'src/qr/mod.rs',
    'src/qr/luma.rs',
    'simulator/preview.rs',
    'simulator/web/*',
    'simulator/export_web.py',
    'tools/build_touch.py',
    'tools/qr_screen.py',
    'tools/demo_fixtures.py',
)
LVGL = ('assets.py', 'patches/*.patch', 'native/*.h', 'sources.lock.json', 'licenses/*')
OUTPUTS = ('signer.js', 'signer.wasm', 'samples.json', 'NOTICE.txt')


def receipt():
    digest = sha256()
    for base, patterns in ((ROOT / 'baremetal', INPUTS), (ROOT / 'firmware/lvgl-app', LVGL)):
        for pattern in patterns:
            for path in sorted(base.glob(pattern)):
                if path.is_file() and path != RECEIPT and not path.name.startswith('.'):
                    digest.update(path.relative_to(ROOT).as_posix().encode() + b'\0')
                    digest.update(sha256(path.read_bytes()).digest())
    return {
        'sources': digest.hexdigest(),
        **{f: sha256((WEB / f).read_bytes()).hexdigest() for f in OUTPUTS},
    }


if __name__ == '__main__':
    current = receipt()
    if '--record' in sys.argv:
        RECEIPT.write_text(json.dumps(current, indent=2) + '\n')
    elif json.loads(RECEIPT.read_text()) != current:
        raise SystemExit(
            'Stale simulator assets or firmware. Run mise run baremetal:web:check and commit the generated changes.'
        )
    else:
        print('Browser firmware and generated assets match the build receipt.')
