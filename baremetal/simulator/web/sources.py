# SPDX-License-Identifier: MIT
"""Fetch missing simulator inputs on clean runners. Never reset an existing checkout."""

import json
from pathlib import Path
import subprocess
import sys

here = Path(__file__).resolve().parent
root = here.parents[1]
pins = json.loads((here / 'pins.json').read_text())
lock = json.loads((root.parent / 'firmware/lvgl-app/sources.lock.json').read_text())
for name in ('application', 'screens', 'lvgl'):
    pins[name] = ['../dist/firmware/sources/lvgl/' + name, lock[name]['url'], lock[name]['commit']]


def verify(fetch):
    for name, (folder, url, revision) in pins.items():
        path = (root / folder).resolve()

        def git(*args):
            return subprocess.check_output(['git', *args], cwd=path, text=True).strip()

        if fetch and not path.exists():
            path.mkdir(parents=True)
            git('init', '-q')
            git('remote', 'add', 'origin', url)
            git('fetch', '--depth=1', 'origin', revision)
            git('checkout', '-q', '--detach', revision)
            if name == 'micropython':
                git('submodule', 'update', '--init', '--depth=1', 'lib/micropython-lib')
        if not (path / '.git').exists() or git('rev-parse', 'HEAD') != revision:
            raise SystemExit(f'Expected {name} @ {revision} in {path}')
        if git('status', '--porcelain', '--untracked-files=no'):
            raise SystemExit(f'Modified tracked files in {name}')
        if name == 'micropython' and not (path / 'lib/micropython-lib/.git').exists():
            raise SystemExit('Initialize lib/micropython-lib in the MicroPython checkout')


if __name__ == '__main__':
    verify('--fetch' in sys.argv)
