# SPDX-License-Identifier: MIT
"""Export the public testbed camera targets for the site."""

import json
from pathlib import Path
import sys

from embit import bip39
from embit.wordlists.bip39 import WORDLIST
from urtypes.crypto import PSBT

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'baremetal/tools'))
sys.path.insert(0, str(ROOT / 'baremetal/app/seedsigner_port'))
from build_touch import grid
import demo_fixtures
import qr_screen
from ur2.ur_decoder import URDecoder

OUT = ROOT / 'website/static/simulator'


def public_targets():
    for length in (16, 32):
        words = bip39.mnemonic_from_bytes(bytes(length)).split()
        numeric = ''.join('%04d' % WORDLIST.index(word) for word in words)
        yield 'seed', numeric

    # The first pass contains each original part once. Loop it without parity
    # frames to make single-step reassembly easy to reproduce.
    cbor = PSBT(demo_fixtures.psbt()).to_cbor()
    parts = qr_screen.ur_parts('crypto-psbt', cbor, 30)
    decoder = URDecoder()
    for part in parts:
        assert decoder.receive_part(part)
    assert decoder.is_success() and decoder.result_message().cbor == cbor
    for part in parts:
        yield 'animated', part

    for text in (
        'SHIELDSIGNER TEXT QR 1',
        'Coffee at the station',
        'Hello from the test bench!',
        'The moon is in orbit now!',
        'Northbound train 42',
        'Blue skies over Denver',
        'Lucky fox, green board',
        'A postcard from orbit',
    ):
        # These byte lengths can be parsed as binary CompactSeedQR.
        assert len(text.encode()) not in (16, 20, 24, 28, 32)
        yield 'text', text


def main():
    targets = {'nothing': [], 'seed': [], 'animated': [], 'text': []}
    for kind, text in [('nothing', ''), *public_targets()]:
        targets[kind].append({'text': text, 'rows': grid(text) if text else []})
    OUT.mkdir(exist_ok=True, parents=True)
    (OUT / 'samples.json').write_text(json.dumps({'targets': targets}, indent=2) + '\n')
    print(len(targets['animated']), 'public PSBT fragments')


if __name__ == '__main__':
    main()
