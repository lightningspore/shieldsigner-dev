# SPDX-License-Identifier: MIT
"""Generate a public optical probe or summarize its USB transcript without saving pixels."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path


COLOR_KEYS = ('brightness', 'contrast', 'saturation', 'hue')


def probe(
    parts,
    count,
    seed,
    target,
    decode=True,
    flicker_hz=None,
    exposure_lines=None,
    gain_code=None,
    meter=False,
    **color,
):
    if not 4 <= count <= 512 or not 1 <= seed <= 1352 or not (target == 0 or 8 <= target <= 200):
        raise ValueError('Expected 4..512 samples, 1..1352 lines and target 0 or 8..200')
    hashes = [hashlib.sha256(part.encode()).hexdigest() for part in parts]
    if not 1 <= len(hashes) <= 32:
        raise ValueError('Expected 1..32 public symbols')
    if any(key not in COLOR_KEYS or not 0 <= value <= 255 for key, value in color.items()):
        raise ValueError('Expected preview color controls in 0..255')
    if flicker_hz not in (None, 0, 50, 60):
        raise ValueError('Expected 0, 50 or 60 Hz')
    if exposure_lines is not None:
        if not 1 <= exposure_lines <= 1352 or target or seed != 122 or flicker_hz is not None:
            raise ValueError('Use 1..1352 manual lines without auto-exposure overrides')
        color['exposure_lines'] = exposure_lines
    if gain_code is not None:
        if exposure_lines is None or not 128 <= gain_code <= 99614:
            raise ValueError('Use 128..99614 gain with manual lines')
        color['gain_code'] = gain_code
    gate = Path(__file__).resolve().parents[1] / 'micropython/camera_light_gate.py'
    return (
        f'TARGET={target}\nSEED={seed}\nCOUNT={count}\nDECODE={decode}\nEXPECTED={hashes!r}\n'
        + f'PREVIEW={color!r}\nFLICKER_HZ={flicker_hz!r}\nMETER={meter!r}\n'
        + gate.read_text()
    )


def summarize(serial):
    lines = serial.splitlines()
    if 'Traceback (most recent call last)' in serial or not re.search(
        r'^@@CONSOLE_DONE [0-9a-f]{24}\r?$', serial, re.M
    ):
        raise ValueError('Incomplete USB session')
    starts = [line.split()[1:] for line in lines if line.startswith('@@LIGHT_START ')]
    ends = [line.split()[1:] for line in lines if line.startswith('@@LIGHT_END ')]
    rows = [list(map(int, line.split()[1:])) for line in lines if line.startswith('@@LIGHT_ROW ')]
    meters = [
        [None if item == 'None' else int(item) for item in line.split()[1:]]
        for line in lines
        if line.startswith('@@LIGHT_METER ')
    ]
    if meters and (
        len(meters) != len(rows) or any(len(m) != 11 or m[0] != i for i, m in enumerate(meters, 1))
    ):
        raise ValueError('Incomplete camera meter data')
    if (
        len(starts) != 1
        or len(starts[0]) != 2
        or len(rows) < 4
        or ends != [[str(len(rows))]]
        or any(len(row) != 9 or min(row) < 0 or row[5] > 32 or max(row[6:]) > 255 for row in rows)
        or any(a[0] >= b[0] for a, b in zip(rows, rows[1:]))
    ):
        raise ValueError('Invalid or incomplete light probe')
    first, ready = map(int, starts[0])
    hits = [row for row in rows if row[5]]
    tail = rows[len(rows) // 2 :]
    return dict(
        first_isp_us=first,
        ready_us=ready,
        frames=len(rows),
        hits=len(hits),
        first_hit_ms=hits[0][0] if hits else None,
        unique_symbols=len({r[5] for r in hits}),
        tail_fps=round((len(tail) - 1) * 1000 / (tail[-1][0] - tail[0][0]), 2),
        rows=rows,
        meters=meters,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('case', choices=('address', 'ur-psbt', 'seedqr', 'text', 'report'))
    parser.add_argument('--fragment', type=int, default=30)
    parser.add_argument('--count', type=int, default=36)
    parser.add_argument('--seed', type=int, default=122)
    parser.add_argument('--target', type=int, default=0)
    parser.add_argument('--flicker-hz', type=int, choices=(0, 50, 60))
    parser.add_argument('--exposure-lines', type=int)
    parser.add_argument('--gain-code', type=int)
    parser.add_argument('--meter', action='store_true', help='Include per-frame ISP readings')
    parser.add_argument('--no-decode', action='store_true')
    for key in COLOR_KEYS:
        parser.add_argument('--' + key, type=int, help='Full Pico preview control (0..255)')
    args = parser.parse_args()
    if args.case == 'report':
        print(json.dumps(summarize(sys.stdin.buffer.read().decode('latin-1'))))
    else:
        from bench_fixtures import payloads

        print(
            probe(
                payloads(args.case, args.fragment),
                args.count,
                args.seed,
                args.target,
                not args.no_decode,
                flicker_hz=args.flicker_hz,
                exposure_lines=args.exposure_lines,
                gain_code=args.gain_code,
                meter=args.meter,
                **{key: vars(args)[key] for key in COLOR_KEYS if vars(args)[key] is not None},
            ),
            end='',
        )


if __name__ == '__main__':
    main()
