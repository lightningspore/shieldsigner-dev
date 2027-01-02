# SPDX-License-Identifier: MIT
"""Generate only public optical test grids for bench_fb.py."""

import argparse
import ast
import re
import sys
from pathlib import Path

import segno

import optical_scan_test as scans
import qr_screen


# Twelve independent public UR equations, each containing exactly three
# source fragments. Positions are one-based in the stock 30-byte encoder.
MIXED_POSITIONS = (31, 51, 52, 54, 57, 86, 97, 101, 106, 107, 111, 120)


def payloads(case, fragment, *, mixed=False):
    if mixed and (case != 'ur-psbt' or fragment != 30):
        raise ValueError('Mixed deck requires the public 30-byte PSBT fixture')
    if case == 'address':
        parts = [scans.ADDRESS]
    elif case == 'text':
        parts = ['SHIELDSIGNER TEXT QR 1']
    elif case == 'seedqr':
        parts = [''.join('%04d' % scans.WORDLIST.index(w) for w in scans.SEED)]
    elif case == 'ur-psbt':
        from urtypes.crypto import PSBT

        parts = qr_screen.ur_parts(
            'crypto-psbt',
            PSBT(scans.fixture_psbt()).to_cbor(),
            fragment,
            extra=max(MIXED_POSITIONS) if mixed else 12,
        )
        if mixed:
            parts = [parts[n - 1] for n in MIXED_POSITIONS]
    else:
        raise ValueError('Unknown public case')
    if len(parts) > 32:
        raise ValueError('Too many frames for bench_fb. Increase the fragment length.')
    return parts


def grids(case, fragment):
    yield from render(payloads(case, fragment))


def render(parts):
    for part in parts:
        qr = segno.make_qr(part, error='l', boost_error=False)
        yield '\n'.join(''.join(str(int(b)) for b in row) for row in qr.matrix_iter(border=4))


def verify(case, serial):
    results = re.findall(r'^@@SCAN_RESULT (\{.*\})\r?$', serial, re.M)
    if (
        len(results) != 1
        or '\n@@CONSOLE_DONE ' not in serial
        or 'Traceback (most recent call last)' in serial
    ):
        raise ValueError('Expected one completed scan without a traceback')
    got = ast.literal_eval(results[0])
    expected = dict(scans.cases(None)[case][1], complete=True, case=case)
    if case == 'seedqr':
        expected['view'] = 'SeedFinalizeView'
    if case == 'ur-psbt':
        expected.update(inputs=1, outputs=2)
    for key, value in expected.items():
        if got.get(key) != value:
            raise ValueError('Unexpected ' + key)
    print('PASS', case, got['view'], got['ms'], 'ms')
    return got


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=('address', 'seedqr', 'ur-psbt', 'text'))
    parser.add_argument('output', type=Path, nargs='?')
    parser.add_argument('--verify', action='store_true', help='Check USB serial.bin from stdin')
    parser.add_argument('--fragment', type=int, default=30)
    args = parser.parse_args()
    if args.verify and args.case == 'text':
        parser.error('Use tools_extra_gate.py for the text case')
    if args.verify:
        verify(args.case, sys.stdin.buffer.read().decode('latin-1'))
        sys.exit(0)
    if not args.output:
        parser.error('Specify an output path or --verify')
    frames = list(grids(args.case, args.fragment))
    args.output.write_text('\n\n'.join(frames) + '\n')
    print(args.case, len(frames), 'frames, widths', sorted({len(f.splitlines()) for f in frames}))
    if args.case == 'ur-psbt':
        print('Expected PSBT digest', scans.psbt_digest(scans.fixture_psbt()))
