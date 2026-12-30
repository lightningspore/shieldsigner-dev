# SPDX-License-Identifier: MIT
"""Check the public QR against full_pico_camera.py serial evidence, in memory."""

import argparse
import subprocess
import sys
from pathlib import Path

from pi_bench import PAYLOAD


def frame_pgm(raw):
    lines = raw.splitlines()
    starts = [i for i, line in enumerate(lines) if line.startswith(b'@@PICO_LUMA_BEGIN ')]
    if len(starts) != 1 or lines.count(b'@@PICO_LUMA_END') != 1:
        raise ValueError('Expected one complete camera frame')
    start = starts[0]
    _, w, h = lines[start].split()
    width, height = int(w), int(h)
    if (width, height) not in ((320, 240), (640, 480)):
        raise ValueError('Unexpected camera dimensions')
    end = lines.index(b'@@PICO_LUMA_END', start)
    if end - start != height + 1:
        raise ValueError('Incomplete camera rows')
    out = bytearray(b'P5\n%d %d\n255\n' % (width, height))
    for y, line in enumerate(lines[start + 1 : end]):
        label, number, data = line.split()
        if label != b'@@PICO_LUMA' or number != str(y).encode() or len(data) != width * 2:
            raise ValueError(f'Invalid camera row {y}')
        out.extend(bytes.fromhex(data.decode('ascii')))
    return bytes(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('serial', help='serial.bin path or - for stdin')
    args = parser.parse_args()
    raw = sys.stdin.buffer.read() if args.serial == '-' else Path(args.serial).read_bytes()
    image = frame_pgm(raw)
    result = subprocess.run(
        ['zbarimg', '--quiet', '--raw', '-'],
        input=image,
        capture_output=True,
        timeout=8,
        check=False,
    )
    if result.returncode or result.stdout.splitlines() != [PAYLOAD.encode()]:
        raise SystemExit('Camera frame complete, expected public QR not decoded')
    print('PASS: exact public QR decoded on host from Luckfox camera frame')


if __name__ == '__main__':
    main()
