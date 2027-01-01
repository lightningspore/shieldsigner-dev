# SPDX-License-Identifier: MIT
"""Check only the simulator's public demo spend, decoded from rendered LCD PNGs."""

import base64
from pathlib import Path
import subprocess
import sys

from embit.ec import Signature
from embit.psbt import PSBT
from urtypes.crypto import PSBT as URPSBT

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'app/seedsigner_port'))
import demo_fixtures
from ur2.ur_decoder import URDecoder


def verify(frames):
    decoder = URDecoder()
    for frame in frames:
        result = subprocess.run(
            ['zbarimg', '--quiet', '--raw', '-'],
            input=base64.b64decode(frame),
            capture_output=True,
            check=False,
        )
        if result.returncode == 4:  # No readable symbol in this frame.
            continue
        result.check_returncode()
        decoder.receive_part(result.stdout.decode('ascii').strip())
        if decoder.is_success():
            break
    assert decoder.is_success(), 'Signed QR did not reassemble'
    signed = PSBT.parse(URPSBT.from_cbor(decoder.result_message().cbor).data)
    original = PSBT.parse(demo_fixtures.psbt())
    assert signed.tx.serialize() == original.tx.serialize()
    [(key, signature)] = signed.inputs[0].partial_sigs.items()
    assert key in original.inputs[0].bip32_derivations
    assert signature[-1] == 1  # SIGHASH_ALL
    assert key.verify(Signature.parse(signature[:-1]), original.sighash(0, sighash=1))
    print('Verified the public testnet PSBT signature from the rendered QR frames')


if __name__ == '__main__':
    verify(sys.stdin.buffer)
