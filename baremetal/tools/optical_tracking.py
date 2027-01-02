# SPDX-License-Identifier: MIT
"""Sustained public reader timing with horizontal jumps or periodic motion."""

import math
from pathlib import Path
from statistics import median

import bench_fb
import camera_light
import optical_trial

COUNT = 96
# Position updates/s, ticks per cycle. Each cycle divides a whole deck loop.
CYCLES = ((60, 0), (60, 72), (60, 24), (60, 12), (20, 6))
# Compare a full application scan at one cycle per deck and a little
# either side of it. Unlike CYCLES these repeat across multiple decks.
PHASE_PERIODS = (68, 72, 76)
PANEL_PERIODS = (72, 0, 76)
# Include both a half-cycle and a full cycle of the 60 Hz bench display.
PANEL_SHUTTERS = tuple((n, round(4386816 / n)) for n in (1224, 680, 340, 816, 408, 612))
APP_LINES = (0, 1224, 680, 408)
METER_PROBES = ('shutter', 'panel')
READER_PROBES = ('tracking', 'motion', *METER_PROBES)
# The paired shutter sweep holds the requested line × Q7 gain product
# constant. (0, 0) leaves the normal auto exposure controller in charge.
SHUTTERS = ((0, 0),) + tuple(
    (lines, 4386816 // lines) for lines in (1224, 816, 612, 408, 204, 102, 51)
)


def panel_gain(lines, period):
    # The dense, stationary deck has a different reference brightness.
    product = 4386816 if period else 1224 * 3900
    return round(product / lines) if lines else 0


def panel_application(request, frames):
    """Apply one bounded shutter setting for the lifetime of one ScanView."""
    period = request.get('period_ticks')
    lines, gain = request.get('request_lines'), request.get('request_gain')
    if (
        type(lines) is not int
        or lines not in APP_LINES
        or type(gain) is not int
        or gain != panel_gain(lines, period)
        or request['gray'] != 24
        or request['budget_ms'] != 6500
        or len(request['hashes']) != len(frames)
        or (request['scale'], request['x'], request['y'])
        != ((8, -145, 10) if period else (7, -128, 0))
    ):
        raise ValueError('Invalid panel application control')
    frames = PhaseFrames(request, frames)
    gate = optical_trial.script(request['case'], request['hashes'], request['budget_ms'])
    return f'OPTICAL_SHUTTER=({lines}, {gain})\n' + gate, frames


class PhaseFrames:
    """Move or hold a deck with three panel updates per symbol."""

    def __init__(self, request, frames):
        panel = request.get('probe') in ('panel', 'panel-app')
        self.period = request.get('period_ticks')
        dense = request.get('probe') == 'panel-app' and self.period == 0
        self.hold_position = request.get('hold_position', False)
        self.rotation = request.get('rotation')
        self.swing = request.get('swing')
        if (
            request['case'] != 'ur-psbt'
            or request.get('fragment') != (120 if dense else 30)
            or len(frames) != (15 if dense else 24)
            or type(self.rotation) is not int
            or not 0 <= self.rotation < len(frames)
            or type(self.period) is not int
            or self.period not in (PANEL_PERIODS if panel else PHASE_PERIODS)
            or type(self.hold_position) is not bool
            or (
                'hold_position' in request
                and (request.get('probe') != 'panel' or self.period != 72)
            )
            or type(self.swing) is not int
            or self.swing != (72 if self.period else 0)
            or type(request.get('position_hz')) is not int
            or request['position_hz'] != 60
            or request['fps'] != 20
            or 'ae_target' in request
            or (panel and ('timing_enabled' in request or self.rotation not in (0, 3, 6, 9)))
            or (
                not panel
                and (
                    request.get('timing_enabled') is not True
                    or 'request_lines' in request
                    or 'request_gain' in request
                )
            )
        ):
            raise ValueError('Invalid scan phase comparison')
        width = len(request['grids'][0].splitlines()) * request['scale']
        if (1024 - width) // 2 < abs(request['x']) + self.swing:
            raise ValueError('Phase sweep would cross the display edge')
        self.ticks = request['position_hz'] // request['fps']
        # Every row has solid margins on both sides. Shifting a single
        # slice across those margins is equivalent to shifting each row.
        # A full 76-tick motion / 72-tick symbol loop takes 1,368
        # frames to repeat, over 3 GB if pre-rendered.
        pad = bytes([request['gray']]) * (4 * self.swing)
        self.frames = [pad + frame + pad for frame in frames]

    def __len__(self):
        return math.lcm(len(self.frames) * self.ticks, self.period or 1)

    def __getitem__(self, tick):
        if not 0 <= tick < len(self):
            raise IndexError(tick)
        frame = self.frames[(self.rotation + tick // self.ticks) % len(self.frames)]
        # In the paired control use the middle position for all three
        # refreshes. Symbol identity, deck phase and write rate stay fixed.
        if self.hold_position:
            tick = tick // self.ticks * self.ticks + self.ticks // 2
        dx = round(self.swing * math.sin(math.tau * tick / self.period)) if self.period else 0
        start = 4 * (self.swing - dx)
        return frame[start : start + 1024 * 600 * 4]


def positions(request):
    """Yield (symbol, panel x) pairs for one seamless deck loop."""
    grids, x, swing = request['grids'], request['x'], request['swing']
    if request['probe'] in ('motion', 'shutter'):
        hz, period, fps = request.get('position_hz'), request.get('period_ticks'), request['fps']
        if (
            type(hz) is not int
            or type(period) is not int
            or (hz, period) not in CYCLES
            or swing != (72 if period else 0)
            or fps not in (10, 20)
        ):
            raise ValueError('Invalid motion period, swing or symbol rate')
        ticks = hz // fps
        # Start the six-step arc at its peak to reach both endpoints.
        wave = math.cos if period == 6 else math.sin
        for i in range(len(grids) * ticks):
            dx = round(swing * wave(math.tau * i / period)) if period else 0
            yield grids[i // ticks], x + dx
    else:
        # Two source slots at each position. The deck wraps after 12 such intervals.
        for i, grid in enumerate(grids):
            yield grid, x + (swing if i % 4 >= 2 else -swing)


def prepare(request):
    hashes = request['hashes']
    optical_trial.validate(request['case'], hashes, request['budget_ms'])
    swing = request['swing']
    if (
        request['case'] != 'ur-psbt'
        or request['fragment'] != 30
        or len(hashes) != 24
        or type(swing) is not int
        or swing not in (0, 24, 72)
        or 'ae_target' in request
    ):
        raise ValueError('Tracking requires the standard public deck and a supported swing')
    preview = {}
    panel = request['probe'] == 'panel'
    if request['probe'] in METER_PROBES:
        pairs = PANEL_SHUTTERS if panel else SHUTTERS
        lines, gain = request.get('request_lines'), request.get('request_gain')
        if type(lines) is not int or type(gain) is not int or (lines, gain) not in pairs:
            raise ValueError('Invalid shutter pair')
        preview['focus_meter'] = True
        if lines:
            preview.update(exposure_lines=lines, gain_code=gain)
    elif 'request_lines' in request or 'request_gain' in request:
        raise ValueError('Manual controls require a shutter probe')
    if panel:
        frames = bench_fb.sequence(
            '\n\n'.join(request['grids']),
            request['scale'],
            request['x'],
            light=request['gray'],
            offset_y=request['y'],
        )
        frames = PhaseFrames(request, frames)
    else:
        frames = []
        for grid, offset in positions(request):
            (frame,) = bench_fb.sequence(
                grid, request['scale'], offset, light=request['gray'], offset_y=request['y']
            )
            frames.append(frame)
    gate = Path(__file__).resolve().parents[1] / 'micropython/camera_light_gate.py'
    code = (
        'import machine\nassert machine.last_reset() is None\n'
        f'PREVIEW={preview!r}\n'
        f'TARGET=0\nSEED=122\nCOUNT={COUNT}\nDECODE=True\nMETER=True\nEXPECTED={hashes!r}\n'
        + gate.read_text()
    )
    return code, frames


def shutter_report(data, request):
    """Check the camera actually ran the requested arm before comparing images."""
    rows, meters = data['rows'], data['meters']
    focus = data.get('focus')
    if not focus or len(focus) != COUNT:
        raise ValueError('Shutter comparison requires focus readings from the current runner')
    lines, gain = request['request_lines'], request['request_gain']
    if (
        not meters
        or len(meters) != COUNT
        or len(rows) != COUNT
        or any(m[10] != int(bool(lines)) for m in meters)
        or (lines and any(r[3:5] != [lines, gain] for r in rows))
    ):
        raise ValueError('Camera did not confirm the shutter configuration')
    # Include startup in the read counts, but compare brightness and exposure
    # in the second half so the automatic controller has time to settle.
    tail = slice(COUNT // 2, None)
    return dict(
        lines=median(r[3] for r in rows[tail]),
        gain=median(r[4] for r in rows[tail]),
        exposure_us=median(m[2] for m in meters[tail]),
        ae_mean_q8=median(m[3] for m in meters[tail]),
        luma_mean=median(r[7] for r in rows[tail]),
        luma_span=median(r[8] - r[6] for r in rows[tail]),
        **{
            key: median(r[i] for r in focus[tail])
            for i, key in enumerate(camera_light.FOCUS_KEYS, 1)
        },
    )


def report(data):
    """Sum only exact public matches. Keep time per hit separate from sustained rates."""
    rows = data['rows']
    readers = data['readers']
    if (
        len(rows) != COUNT
        or not readers
        or len(readers) != COUNT
        or not data['tail_stage_medians']
        or any(not 0 <= r[5] <= 24 for r in rows)
        or any(a[0] >= b[0] for a, b in zip(rows, rows[1:]))
    ):
        raise ValueError('Invalid tracking data')
    matched = [r for r in readers if r[1]]
    if len(matched) != data['hits'] or any(bool(a[5]) != bool(b[1]) for a, b in zip(rows, readers)):
        raise ValueError('Reader and symbol counts disagree')
    return dict(
        attempts=COUNT,
        hits=len(matched),
        distinct=len({r[5] for r in rows if r[5]}),
        first_hit_ms=data['first_hit_ms'],
        longest_miss=data['longest_miss_streak'],
        tail_fps=data['tail_fps'],
        tail_matches_s=data['tail_matches_per_s'],
        median_hit_reader_us=median(r[6] for r in matched) if matched else None,
        median_hit_other_us=median(r[7] - r[6] for r in matched) if matched else None,
        **data['tail_stage_medians'],
        color_matches=data['blue_hits'],
        symbol_trace=''.join(optical_trial.SYMBOLS[r[5] - 1] if r[5] else '.' for r in rows),
    )


def read_result(serial):
    return camera_light.summarize(serial)
