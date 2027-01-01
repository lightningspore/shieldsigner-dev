# SPDX-License-Identifier: MIT
"""Combine the simulator's dependency notices without publishing machine paths."""

import json
import os
from pathlib import Path
import subprocess

here = Path(__file__).resolve().parent
root = here.parents[1]
repo = root.parent
tools = root / '.tools'
emscripten = Path(os.environ['EMSDK']) / 'upstream/emscripten'
licenses = repo / 'firmware/lvgl-app/licenses'
sources = repo / 'dist/firmware/sources/lvgl'
notice = [
    'ShieldSigner browser simulator',
    'Source and build instructions at https://github.com/lightningspore/shieldsigner-dev/tree/main/baremetal/simulator',
    'The browser build replaces hardware peripherals and uses the project’s patched landscape screens.',
    'See firmware/lvgl-app/licenses/README.txt for the remaining screen and icon licensing questions.',
    'JSON for Modern C++ 3.11.3, Copyright 2013-2023 Niels Lohmann',
]
pins = json.loads((repo / 'firmware/lvgl-app/sources.lock.json').read_text())
for key in ('application', 'screens', 'lvgl'):
    notice.append(pins[key]['url'] + ' @ ' + pins[key]['commit'])


def add(name, path):
    notice.extend(['', name, '-' * len(name), path.read_text().strip()])


for path in sorted((root / 'app').glob('LICENSE.*')):
    add(path.name[8:], path)
add('MicroPython', root / 'micropython/LICENSE.upstream')
add('LVGL', sources / 'lvgl/LICENCE.txt')
add('ZXing-C++', repo / '.tools/zxing-cpp-3.1.1/LICENSE')
add('libsecp256k1', tools / 'secp256k1/COPYING')
add('PCRE2', tools / 'pcre2/LICENCE.md')
add('Emscripten', emscripten / 'LICENSE')
add('musl', emscripten / 'system/lib/libc/musl/COPYRIGHT')
for lib in ('libcxx', 'libcxxabi', 'libunwind'):
    add(lib, emscripten / 'system/lib' / lib / 'LICENSE.TXT')
for file in ('nlohmann-json-MIT', 'Montserrat-OFL', 'FontAwesome5-LICENSE', 'Apache-2.0'):
    add(file, licenses / (file + '.txt'))
for record in json.loads((licenses / 'font-name-records.json').read_text()):
    if any(
        font in record['path'].lower() for font in ('inconsolata', 'opensans', 'seedsigner-icons')
    ):
        notice.append(record['path'] + ' ' + ' '.join(record['names']['0']))

metadata = json.loads(
    subprocess.check_output(
        [
            'rustup',
            'run',
            '1.93.1',
            'cargo',
            'metadata',
            '--locked',
            '--format-version=1',
            '--filter-platform',
            'wasm32-unknown-emscripten',
        ],
        cwd=here,
    )
)
for package in metadata['packages']:
    if not package['source']:
        continue
    folder = Path(package['manifest_path']).parent
    for name in ('COPYRIGHT', 'LICENSE-MIT', 'LICENSE-MIT.md', 'LICENSE'):
        path = folder / name
        if path.is_file():
            add(package['name'] + ' ' + package['version'], path)
            if name != 'COPYRIGHT':
                break

text = '\n'.join(line.rstrip() for line in '\n'.join(notice).splitlines())
(repo / 'website/static/simulator/NOTICE.txt').write_text(text + '\n')
