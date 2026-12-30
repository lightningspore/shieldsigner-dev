# SPDX-License-Identifier: MIT
"""Check the complete deterministic USB stream, not just its final marker."""

import argparse
import sys
from pathlib import Path


def check(raw):
    lines = raw.splitlines()
    starts = [i for i, line in enumerate(lines) if line.startswith(b'@@USB_BEFORE ')]
    ends = [i for i, line in enumerate(lines) if line.startswith(b'@@USB_AFTER ')]
    if len(starts) != 1 or len(ends) != 1:
        raise ValueError('Missing or repeated USB test markers')
    rows = lines[starts[0] + 1 : ends[0]]
    total = 0
    for i in range(512):
        size = (63, 64, 65, 511, 512, 513, 640, 1024)[i % 8]
        expected = b'%04d:' % i + bytes([65 + i % 26]) * size
        if i >= len(rows) or rows[i] != expected:
            raise ValueError(f'First incomplete or corrupt row {i}, received {len(rows)} rows')
        total += size
    if len(rows) != 512:
        raise ValueError('Extra data in USB stream')
    return total


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('serial', help='serial.bin or - for stdin')
    path = parser.parse_args().serial
    count = check(sys.stdin.buffer.read() if path == '-' else Path(path).read_bytes())
    print(f'PASS 512 rows, {count} payload bytes')
