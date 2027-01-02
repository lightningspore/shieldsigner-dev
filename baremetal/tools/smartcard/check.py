# SPDX-License-Identifier: MIT
"""Run the physical reader's discovery path against two unconfigured Java applets."""

from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CACHE = ROOT / 'build/card/sim'
JAR = CACHE / 'jcardsim.jar'
MAVEN = 'https://repo.maven.apache.org/maven2/com/klinec/jcardsim/3.0.5.11/jcardsim-3.0.5.11.jar'
DIGEST = 'f6c3b6b8140401a47cf39d7b9dbfc052e381474c6c3b22018051024be1fca97c'
PINS = {
    'Seedkeeper-Applet': '2e59f0653c5dd39f6793ee5c41ee7344ffdeb48f',
    'SatochipApplet': '3e99a03a84a3ffb83b3245400d62931a2f2d0cce',
}
sys.path.insert(0, str(ROOT / 'tests'))
from test_smartcard import Bridge


def sources(temp):
    CACHE.mkdir(exist_ok=True, parents=True)
    if not JAR.exists():
        with urlopen(MAVEN, timeout=30) as response:
            jar = response.read()
        if sha256(jar).hexdigest() != DIGEST:
            raise RuntimeError('Unexpected simulator download')
        JAR.write_bytes(jar)
    if sha256(JAR.read_bytes()).hexdigest() != DIGEST:
        raise RuntimeError('Unexpected simulator jar')
    for project, revision in PINS.items():
        repo = CACHE / project
        git = ['git', '-C', repo]
        if not repo.exists():
            subprocess.run(['git', 'init', '--bare', '-q', repo], check=True)
        if subprocess.run([*git, 'cat-file', '-e', revision], stderr=subprocess.DEVNULL).returncode:
            url = f'https://github.com/Toporin/{project}.git'
            subprocess.run([*git, 'fetch', '--depth=1', url, revision], check=True)
        # Only compile pinned source files. No project build scripts or hardware tools.
        paths = subprocess.check_output(
            [*git, 'ls-tree', '-r', '--name-only', revision, 'src/main/java'], text=True
        )
        dest = temp / project
        dest.mkdir()
        for name in paths.splitlines():
            if name.endswith('.java'):
                path = dest / Path(name).name
                path.write_bytes(subprocess.check_output([*git, 'show', revision + ':' + name]))
                yield path


def run(temp):
    java = list(sources(temp))
    exe = temp / 'commands'
    subprocess.run(['rustc', '--edition', '2021', HERE / 'commands.rs', '-o', exe], check=True)
    commands = subprocess.check_output([exe], text=True).splitlines()
    subprocess.run(
        ['javac', '-proc:none', '-cp', JAR, '-d', temp, *java, HERE / 'Probe.java'], check=True
    )
    result = subprocess.check_output(
        ['java', '-cp', f'{temp}:{JAR}', 'Probe', *commands], text=True
    )
    for aid, expected, steps in (('SeedKeeper', '0.1', [0, 2]), ('SatoChip', '0.2', [0, 1, 3])):
        b = Bridge()
        for line in result.splitlines():
            if line.startswith('REPLY ' + aid + ' '):
                _, _, index, data = line.split()
                b.apps[0x310 + int(index)] = bytes.fromhex(data)
        name = 'Satochip' if aid == 'SatoChip' else aid
        if list(b.apps) != [0x310 + i for i in steps] or b.reader.identify() != {
            'wallet': name,
            'version': expected,
        }:
            raise RuntimeError('Discovery failed for ' + name)
        if b.ops[4:-2] != list(b.apps) or b.reader.blocked:
            raise RuntimeError('Unexpected session for ' + name)
        print('PASS', name, expected, 'in jCardSim')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as scratch:
        run(Path(scratch))
