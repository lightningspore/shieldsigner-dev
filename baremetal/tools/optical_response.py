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

import optical_rows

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


def projections(times, bands, hz):
    # Complex amplitude of the fundamental. Remove the per-region DC first.
    angle = -math.tau * hz / 1000
    basis = [complex(math.cos(t * angle), math.sin(t * angle)) for t in times]
    return [sum(level * z for level, z in zip(band, basis)) * (2 / len(times)) for band in bands]


def flicker(times, bands, reference=60.04):
    """Measure the sampled beat and check the phase shift across sensor rows."""
    centered = []
    for band in bands:
        mean = fmean(band)
        centered.append([x - mean for x in band])
    step_ms = (times[-1] - times[0]) / (len(times) - 1)
    bin_hz = 1000 / (step_ms * len(times))

    def power(freq):
        return sum(abs(a) ** 2 for a in projections(times, centered[:5], freq))

    # Search the sampled spectrum without picking an alias first. Refine within
    # one bin, avoiding DC and Nyquist.
    peak = max(range(1, len(times) // 2), key=lambda k: power(k * bin_hz))
    beat = max(((peak + k / 50) * bin_hz for k in range(-49, 50)), key=power)
    waves = projections(times, centered, beat)
    phases = [0.0]
    for a, b in zip(waves[:4], waves[1:5]):
        z = b * a.conjugate()
        phases.append(phases[-1] + math.atan2(z.imag, z.real))
    signed_hz = linear_regression(ROWS, phases).slope * 1000 * VTS / (math.tau * step_ms)
    amps = [abs(z) for z in projections(times, centered, reference)]
    noise = fmean(math.sqrt(fmean(x * x for x in col)) for col in centered[:5])
    return beat, signed_hz, fmean(amps[:5]), amps[6], noise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', nargs='?', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--fixed', action='store_true', help='Analyze the static display control')
    mode.add_argument(
        '--paths', action='store_true', help='Check simultaneous row paths against panel alignment'
    )
    mode.add_argument('--bin-ms', type=int, choices=range(2, 7), default=3)
    args = parser.parse_args()
    name = 'fixed' if args.fixed else 'edges'
    path = args.path or EVIDENCE / f'camera-sc3336-{name}.csv.gz'
    writer = csv.writer(sys.stdout, lineterminator='\n')
    if args.paths:
        optical_rows.geometry(writer, args.path or EVIDENCE / 'camera-sc3336-paths.csv.gz')
        return
    metrics = (
        'beat_hz signed_row_hz amp_60_04 dark_amp_60_04 temporal_sd'
        if args.fixed
        else 'row_us rise_ms fall_ms opposite_r'
    )
    writer.writerow(('ticks gray lines gain_q7 frame_ms shutter_ms ' + metrics).split())
    for meta, times, bands in trials(path):
        ticks, gray, lines, gain = meta[:4]
        if bool(ticks) == args.fixed:
            raise ValueError('Data and selected display mode disagree')
        period = times[-1] / (len(times) - 1)
        if args.fixed:
            stats = flicker(times, bands)
        else:
            stats = (*edges(times, bands, ticks, args.bin_ms), correlation(bands[2], bands[-1]))
        values = (period, lines * period / VTS, *stats)
        writer.writerow([ticks, gray, lines, gain, *[f'{v:.3f}' for v in values]])


if __name__ == '__main__':
    main()
