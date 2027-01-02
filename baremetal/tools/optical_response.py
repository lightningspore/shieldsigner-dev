# SPDX-License-Identifier: MIT
"""Estimate rolling readout and display response from SC3336 RAW10 region sums."""

import argparse
import csv
import gzip
import itertools
import math
from pathlib import Path
from statistics import correlation, fmean, linear_regression
import sys

EVIDENCE = Path(__file__).resolve().parents[1] / 'evidence'
ROWS = (326, 499, 675, 854, 1037)
VTS = 1408
PIXELS = 80 * 16
HEADER = (
    'ticks gray lines gain_q7 settle_ms writes skipped frame end_us slot '
    'signal0 signal1 signal2 signal3 signal4 bright dark opposite sample_us'
).split()


def validate(meta, data):
    ticks, gray, lines, gain, delay, writes, skipped = meta
    if ticks not in (0, 13, 17) or gray not in ((24, 48) if ticks else (0, 24, 48)):
        raise ValueError('Unknown display geometry')
    if not 1 <= lines <= 1352 or gain != round((1096704 if gray == 48 else 4386816) / lines):
        raise ValueError('Unexpected exposure product')
    count = 384 if ticks else 256
    if len(data) != count or skipped:
        raise ValueError('Incomplete trial or missed display update')
    if ticks and writes * 1_000_000 < data[-1][1] * 60 or not ticks and writes != 1:
        raise ValueError('Display write count inconsistent with recorded interval')
    if delay != {0: 300, 13: 250, 17: 267}[ticks]:
        raise ValueError('Unexpected display lead time')
    for i, row in enumerate(data):
        frame, end, slot, *sums, cost = row
        if frame != i or slot not in (0, 1) or slot != (data[0][2] ^ (i & 1)):
            raise ValueError('Missing or repeated RAW slot')
        if (i == 0 and end != 0) or (i > 0 and not 34000 < end - data[i - 1][1] < 35000):
            raise ValueError('Invalid frame timing')
        if len(sums) != 8 or not 0 < cost < 34000 or not all(0 <= s <= PIXELS * 1023 for s in sums):
            raise ValueError('Invalid RAW sample')


def trials(path):
    seen = set()
    with gzip.open(path, 'rt', encoding='ascii', newline='') as stream:
        rows = csv.reader(stream)
        if next(rows, None) != HEADER:
            raise ValueError('Unknown RAW data columns')
        records = (tuple(map(int, row)) for row in rows)
        for meta, group in itertools.groupby(records, lambda r: r[:7]):
            key = meta[:3]
            if key in seen:
                raise ValueError('Duplicate trial')
            seen.add(key)
            data = [row[7:] for row in group]
            validate(meta, data)
            times = [r[1] / 1000 for r in data]
            bands = [[s / PIXELS for s in col] for col in list(zip(*data))[3:11]]
            yield meta, times, bands


def crossings(pairs, bin_ms):
    """Bin in time and pool adjacent violators for a monotone step of either polarity."""
    bins = {}
    for t, value in pairs:
        bins.setdefault(math.floor(t / bin_ms), []).append((t, value))
    blocks = []
    for k in sorted(bins):
        times, levels = zip(*bins[k])
        blocks.append((sum(times), sum(levels), len(times)))
        while len(blocks) > 1:
            a, b = blocks[-2:]
            if a[1] / a[2] < b[1] / b[2]:
                break
            blocks[-2:] = [tuple(x + y for x, y in zip(a, b))]
    curve = [(t / n, v / n) for t, v, n in blocks]

    def at(level):
        for (t0, v0), (t1, v1) in zip(curve, curve[1:]):
            if v0 <= level <= v1:
                return t0 + (level - v0) * (t1 - t0) / (v1 - v0)
        raise ValueError('Missing transition')

    return at(0.1), at(0.5), at(0.9)


def edges(times, bands, ticks, bin_ms=3):
    half = ticks * 1000 / 60
    omega = math.pi / half
    middle = fmean(bands[2])
    c = sum((u - middle) * math.cos(omega * t) for u, t in zip(bands[2], times))
    s = sum((u - middle) * math.sin(omega * t) for u, t in zip(bands[2], times))
    peak = math.atan2(s, c) / omega
    phase = [(t - peak + half) % (2 * half) - half for t in times]
    period = (times[-1] - times[0]) / (len(times) - 1)
    together = [[], []]
    centers = []
    for row, values in zip(ROWS, bands):
        lo = fmean(u for q, u in zip(phase, values) if abs(q) > half / 2 + 60)
        hi = fmean(u for q, u in zip(phase, values) if abs(q) < half / 2 - 60)
        if hi - lo < 10:
            raise ValueError('Insufficient contrast')
        sites = []
        for j, sign in enumerate((-1, 1)):
            # Reverse time on falling transitions. Both curves now run dark to bright.
            side = [
                (half / 2 - abs(q), (u - lo) / (hi - lo))
                for q, u in zip(phase, values)
                if q * sign > 0
            ]
            sites.append(crossings(side, 5)[1])
            delta = period * (row - ROWS[2]) / VTS
            together[j].extend((x - sign * delta, u) for x, u in side)
        # Use unshifted sites to check the row timing independently of VTS.
        centers.append((sites[0] - sites[1]) / 2)
    row_us = -linear_regression(ROWS, centers).slope * 1000
    rise, fall = [crossings(side, bin_ms) for side in together]
    return row_us, rise[2] - rise[0], fall[2] - fall[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        'path', nargs='?', type=Path, default=EVIDENCE / 'camera-sc3336-edges.csv.gz'
    )
    parser.add_argument('--bin-ms', type=int, choices=range(2, 7), default=3)
    args = parser.parse_args()
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow(
        'ticks gray lines gain_q7 frame_ms shutter_ms row_us rise_ms fall_ms opposite_r'.split()
    )
    for meta, times, bands in trials(args.path):
        ticks, gray, lines, gain = meta[:4]
        if not ticks:
            raise ValueError('Expected moving display data')
        period = times[-1] / (len(times) - 1)
        stats = edges(times, bands, ticks, args.bin_ms)
        values = (period, lines * period / VTS, *stats, correlation(bands[2], bands[-1]))
        writer.writerow([ticks, gray, lines, gain, *[f'{v:.3f}' for v in values]])


if __name__ == '__main__':
    main()
