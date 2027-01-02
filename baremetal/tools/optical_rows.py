# SPDX-License-Identifier: MIT
"""Replay sparse rolling-shutter row sums and the three-path panel scanout check."""

import csv
import gzip
import itertools
import json
import math
from pathlib import Path
from statistics import fmean, linear_regression

EVIDENCE = Path(__file__).resolve().parents[1] / 'evidence'
CENTERS = range(8, 1296, 16)
REFERENCE = 60.04


def series(path, *, paths=False):
    """Check the contiguous capture first, including alignment between paths."""
    n = 3 if paths else 1
    pixels = 64 if paths else 256
    header = 'gray lines gain_q7 frame end_us slot sample_us'.split()
    if paths:
        header.append('path')
    header.extend(f'row{r - (2 if paths else 8)}' for r in CENTERS)
    seen = set()
    with gzip.open(path, 'rt', encoding='ascii', newline='') as stream:
        reader = csv.reader(stream)
        if next(reader, None) != header:
            raise ValueError('Unexpected band layout')
        for key, group in itertools.groupby(
            (tuple(map(int, row)) for row in reader), lambda r: r[:3]
        ):
            gray, lines, gain = key
            if key in seen or gray not in (0, 24, 48) or not 1 <= lines <= 1352:
                raise ValueError('Invalid band trial')
            seen.add(key)
            if gain != round((1096704 if gray == 48 else 4386816) / lines):
                raise ValueError('Unexpected band exposure')
            rows = list(group)
            if len(rows) != 64 * n or rows[0][4] != 0 or rows[0][5] not in (0, 1):
                raise ValueError('Incomplete band trial')
            times = []
            for i in range(64):
                frame, end, slot, cost = rows[n * i][3:7]
                if (frame, slot) != (i, rows[0][5] ^ (i & 1)) or not 0 < cost < 34000:
                    raise ValueError('Bad slot or overrun')
                if times and not 34000 < end - times[-1] < 35000:
                    raise ValueError('Missed frame')
                times.append(end)
                for axis in range(n):
                    row = rows[n * i + axis]
                    if row[3:7] != rows[n * i][3:7] or (paths and row[7] != axis):
                        raise ValueError('Misaligned paths')
                    if len(row) != len(header) or not all(
                        0 <= v <= 1023 * pixels for v in row[-81:]
                    ):
                        raise ValueError('Invalid sample')
            for axis in range(n):
                yield key, axis, times, [row[-81:] for row in rows[axis::n]]


def panel_slope(matrix, axis):
    # Invert the marker map at the sampled centers. Its input grid has 120 px spacing.
    heights = []
    for y in CENTERS:
        target = 1035 + math.trunc((1 - axis) * (675 - y) * 353 / 1000)
        x = target // 16 * 16 + 8
        a, b, c = (v - x * 640 / 2304 * z for v, z in zip(matrix[0], matrix[2]))
        d, e, f = (v - y * 480 / 1296 * z for v, z in zip(matrix[1], matrix[2]))
        heights.append(300 + 120 * (c * d - a * f) / (a * e - b * d))
    return linear_regression(CENTERS, heights).slope


def wave(times, readings):
    """Temporal projection, followed by coherent summation along the rolling rows."""
    weights = [
        complex(math.cos(angle), math.sin(angle))
        for angle in (-math.tau * REFERENCE * t / 1e6 for t in times)
    ]
    components = []
    for band in zip(*readings):
        mean = fmean(band)
        components.append(sum((v - mean) * z for v, z in zip(band, weights)) * 2 / len(times) / 64)
    step = times[-1] / (len(times) - 1) / 1e6 / 1408

    def level(hz):
        angle = -math.tau * hz * step
        return abs(
            sum(
                z * complex(math.cos(angle * r), math.sin(angle * r))
                for z, r in zip(components, CENTERS)
            )
        ) / len(CENTERS)

    coarse = max(range(0, 161), key=level)
    best = max((coarse + i / 10 for i in range(-9, 10)), key=level)
    amplitude = level(best)
    return amplitude, best if amplitude >= 2 else None


def geometry(writer, path):
    maps = json.loads(path.with_suffix('').with_suffix('.json').read_text())
    writer.writerow(
        'gray lines gain_q7 path panel_dy_per_row expected_hz coherent_dn apparent_hz'.split()
    )
    for key, axis, times, readings in series(path, paths=True):
        slope = fmean(panel_slope(maps[k]['matrix'], axis) for k in ('before', 'after'))
        row_rate = (len(times) - 1) * 1408 * 1e6 / times[-1]
        predicted = REFERENCE - row_rate * slope / 600
        amplitude, best = wave(times, readings)
        writer.writerow(
            [
                *key,
                axis,
                f'{slope:.5f}',
                f'{predicted:.2f}',
                f'{amplitude:.3f}',
                f'{best:.1f}' if best is not None else '',
            ]
        )
