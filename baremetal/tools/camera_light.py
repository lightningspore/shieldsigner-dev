# SPDX-License-Identifier: MIT
"""Generate a public optical probe or summarize its USB transcript without saving pixels."""

import argparse
import hashlib
import json
import re
import sys
from itertools import groupby
from pathlib import Path
from statistics import median


BAYER_ISO = tuple(50 << i for i in range(11))
COLOR_KEYS = ('brightness', 'contrast', 'saturation', 'hue')
FOCUS_KEYS = ('awb_red_q8', 'awb_blue_q8', 'focus_v1', 'focus_v2', 'focus_h1', 'focus_h2')


def probe(
    parts,
    count,
    seed,
    target,
    decode=True,
    flicker_hz=None,
    exposure_lines=None,
    gain_code=None,
    bayer_nr_iso=None,
    meter=False,
    focus_meter=False,
    **color,
):
    if not 4 <= count <= 512 or not 1 <= seed <= 1352 or not (target == 0 or 8 <= target <= 200):
        raise ValueError('Expected 4..512 samples, 1..1352 lines and target 0 or 8..200')
    hashes = [hashlib.sha256(part.encode()).hexdigest() for part in parts]
    if not 1 <= len(hashes) <= 32:
        raise ValueError('Expected 1..32 public symbols')
    if any(key not in COLOR_KEYS or not 0 <= value <= 255 for key, value in color.items()):
        raise ValueError('Expected preview color controls in 0..255')
    if type(focus_meter) is not bool:
        raise ValueError('Expected a boolean focus_meter')
    if focus_meter:
        color['focus_meter'] = True
        meter = True
    if bayer_nr_iso is not None:
        if bayer_nr_iso not in BAYER_ISO:
            raise ValueError('Expected a calibrated Bayer noise-reduction ISO')
        color['bayer_nr_iso'] = bayer_nr_iso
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
    focus = [
        list(map(int, line.split()[1:])) for line in lines if line.startswith('@@LIGHT_FOCUS ')
    ]
    if focus and (
        not meters
        or len(focus) != len(rows)
        or any(
            len(row) != len(FOCUS_KEYS) + 1
            or row[0] != i
            or not all(0 < v < 4096 for v in row[1:3])
            or not all(0 <= v < 225 * (1 << 22) for v in row[3:])
            for i, row in enumerate(focus, 1)
        )
    ):
        raise ValueError('Invalid or incomplete focus readings')
    readers = [
        [int(item) for item in line.split()[1:]]
        for line in lines
        if line.startswith('@@LIGHT_READER ')
    ]
    if meters:
        # Old transcripts predate the three per-stage duration fields.
        fields = len(meters[0])
        if (
            fields not in (11, 14)
            or len(meters) != len(rows)
            or any(len(m) != fields or m[0] != i for i, m in enumerate(meters, 1))
        ):
            raise ValueError('Incomplete camera meter data')
        if fields == 14 and (
            meters[0][11:13] != [None, None]
            or any(m[13] is None or m[13] <= 0 for m in meters)
            or any(m[11] is None or m[11] < 0 or m[12] is None or m[12] <= 0 for m in meters[1:])
        ):
            raise ValueError('Invalid camera stage timings')
    if (
        len(starts) != 1
        or len(starts[0]) != 2
        or len(rows) < 4
        or ends != [[str(len(rows))]]
        or any(len(row) != 9 or min(row) < 0 or row[5] > 32 or max(row[6:]) > 255 for row in rows)
        or any(a[0] >= b[0] for a, b in zip(rows, rows[1:]))
    ):
        raise ValueError('Invalid or incomplete light probe')
    if readers:
        if len(readers) != len(rows) or not meters:
            raise ValueError('Incomplete reader data')
        for i, (reader, sample) in enumerate(zip(readers, rows), 1):
            if len(reader) != 8:
                raise ValueError('Invalid reader data')
            frame, path, mask, calls, fmt, inverted, read_us, total_us = reader
            if (
                frame != i
                or not 0 <= path <= 4
                or bool(path) != bool(sample[5])
                or not 0 < mask < 16
                or (path and not mask & (1 << (path - 1)))
                or not mask.bit_count() <= calls <= 2 * mask.bit_count()
                or not 0 <= fmt <= 3
                or inverted not in (0, 1)
                or not 0 <= read_us <= total_us
                or not total_us
            ):
                raise ValueError('Invalid reader timing, path or frame')
    rejected = [line.split()[1:] for line in lines if line.startswith('@@LIGHT_REJECTED ')]
    if rejected and (
        len(rejected) != 1
        or len(rejected[0]) != 1
        or not readers
        or not 0 <= int(rejected[0][0]) <= sum(r[3] // 2 for r in readers)
    ):
        raise ValueError('Invalid Micro QR rejection count')
    blue = [line.split()[1:] for line in lines if line.startswith('@@LIGHT_BLUE ')]
    blue_attempts = blue_hits = None
    if blue:
        if len(blue) != 1 or len(blue[0]) != 2 or not readers:
            raise ValueError('Incomplete Cb fallback counters')
        blue_attempts, blue_hits = map(int, blue[0])
        if not (
            0 <= blue_hits <= blue_attempts <= sum(bool(r[2] & 4) for r in readers)
            and blue_hits <= sum(r[1] == 3 for r in readers)
        ):
            raise ValueError('Invalid Cb fallback counters')
    first, ready = map(int, starts[0])
    hits = [row for row in rows if row[5]]
    misses = [row for row in rows if not row[5]]
    streaks = (
        sum(1 for _ in group) for missed, group in groupby(rows, lambda r: not r[5]) if missed
    )
    tail = rows[len(rows) // 2 :]
    # Timestamps are decode completions. The first tail row starts the
    # observation interval, so only subsequent results count toward rates.
    span_ms = tail[-1][0] - tail[0][0]
    tail_hits = sum(bool(row[5]) for row in tail[1:])
    stage_medians = None
    if meters and len(meters[0]) == 14:
        stage_medians = {
            key: median(m[i] for m in meters[len(rows) // 2 :])
            for i, key in enumerate(('raw_wait_us', 'isp_us', 'feedback_us'), 11)
        }
    return dict(
        first_isp_us=first,
        ready_us=ready,
        frames=len(rows),
        hits=len(hits),
        first_hit_ms=hits[0][0] if hits else None,
        unique_symbols=len({r[5] for r in hits}),
        longest_miss_streak=max(streaks, default=0),
        median_hit_decode_ms=median(row[2] for row in hits) if hits else None,
        median_miss_decode_ms=median(row[2] for row in misses) if misses else None,
        tail_fps=round((len(tail) - 1) * 1000 / span_ms, 2),
        tail_matches_per_s=round(tail_hits * 1000 / span_ms, 2),
        tail_stage_medians=stage_medians,
        rows=rows,
        meters=meters,
        focus=focus,
        readers=readers,
        rejected_micro_candidates=int(rejected[0][0]) if rejected else None,
        blue_attempts=blue_attempts,
        blue_hits=blue_hits,
        reader_paths={
            label: sum(r[1] == i for r in readers)
            for i, label in enumerate(('miss', 'reduced', 'tracked', 'local', 'native'))
        }
        if readers
        else None,
        median_reader_us=median(r[6] for r in readers) if readers else None,
        median_overhead_us=median(r[7] - r[6] for r in readers) if readers else None,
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
    parser.add_argument('--bayer-nr-iso', type=int, choices=BAYER_ISO)
    parser.add_argument('--meter', action='store_true', help='Include per-frame ISP readings')
    parser.add_argument(
        '--focus-meter', action='store_true', help='Enable RAWAF and include per-frame ISP readings'
    )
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
                bayer_nr_iso=args.bayer_nr_iso,
                meter=args.meter,
                focus_meter=args.focus_meter,
                **{key: vars(args)[key] for key in COLOR_KEYS if vars(args)[key] is not None},
            ),
            end='',
        )


if __name__ == '__main__':
    main()
