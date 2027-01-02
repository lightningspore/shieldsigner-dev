# SPDX-License-Identifier: MIT
"""Plan a public Full Pico optical sweep. Only --runner starts a hardware session."""

import argparse
import csv
from dataclasses import asdict, dataclass
from functools import cache
from itertools import permutations
import json
from pathlib import Path
import subprocess
import sys

import optical_arrival
import optical_map
import optical_trial
import optical_tracking

COMPACT = {30: 11, 80: 8, 120: 7, 200: 6}


@dataclass(frozen=True)
class Scene:
    case: str = 'ur-psbt'
    fragment: int = 30
    scale: int = 11
    gray: int = 255
    fps: int = 10
    x: int = -128
    y: int = 0
    budget_ms: int = 6500


@dataclass(frozen=True)
class ExposureScene(Scene):
    ae_target: int = 0


@dataclass(frozen=True)
class TrackingScene(Scene):
    swing: int = 0


@dataclass(frozen=True)
class MotionScene(TrackingScene):
    position_hz: int = 60
    period_ticks: int = 0


@dataclass(frozen=True)
class ShutterScene(MotionScene):
    request_lines: int = 0
    request_gain: int = 0


@dataclass(frozen=True)
class PanelScene(ShutterScene):
    rotation: int = 0


@dataclass(frozen=True)
class PanelStepScene(PanelScene):
    hold_position: bool = False


@dataclass(frozen=True)
class PhaseScene(MotionScene):
    rotation: int = 0
    timing_enabled: bool = True


@dataclass(frozen=True)
class TimingScene(Scene):
    timing_enabled: bool = True


def panel_periods(index):
    periods = optical_tracking.PANEL_PERIODS
    return periods[index:] + periods[:index] if index < 3 else periods[::-1]


def panel_scenes(index):
    # Four passes change the starting symbol, period order and shutter order.
    pairs = optical_tracking.PANEL_SHUTTERS
    for period in panel_periods(index):
        shift = (3 * (index // 2) + 2 * optical_tracking.PANEL_PERIODS.index(period)) % len(pairs)
        controls = pairs[shift:] + pairs[:shift]
        for lines, gain in controls[::-1] if index % 2 else controls:
            yield PanelScene(
                swing=72 if period else 0,
                period_ticks=period,
                rotation=3 * index,
                gray=24,
                fps=20,
                budget_ms=30000,
                scale=8,
                x=-145,
                y=10,
                request_lines=lines,
                request_gain=gain,
            )


def panel_app_scenes(index):
    # Each arm occupies each position once per scene over four passes.
    order = ((0, 1, 3, 2), (1, 2, 0, 3), (2, 3, 1, 0), (3, 0, 2, 1))[index]
    for period in panel_periods(index):
        shift = optical_tracking.PANEL_PERIODS.index(period)
        for arm in order[shift:] + order[:shift]:
            lines = optical_tracking.APP_LINES[arm]
            yield PanelScene(
                fragment=30 if period else 120,
                scale=8 if period else 7,
                gray=24,
                fps=20,
                x=-145 if period else -128,
                y=10 if period else 0,
                swing=72 if period else 0,
                period_ticks=period,
                request_lines=lines,
                request_gain=optical_tracking.panel_gain(lines, period),
                rotation=index * 3,
            )


def scenes(profile, pass_index=0):
    if profile == 'panel-step':
        index = pass_index % 4
        return [
            PanelStepScene(**asdict(scene), hold_position=hold)
            for scene in panel_scenes(index)
            if scene.period_ticks == 72 and scene.request_lines in (1224, 680, 408)
            for hold in ((True, False) if index % 2 else (False, True))
        ]
    if profile == 'panel-app':
        return list(panel_app_scenes(pass_index % 4))
    if profile == 'panel':
        return list(panel_scenes(pass_index % 4))
    if profile == 'phase':
        # One UR deck takes 72 display ticks. Hold amplitude and launch
        # fixed within each triplet and counterbalance the order.
        return [
            PhaseScene(
                scale=8,
                gray=24,
                fps=20,
                x=-145,
                y=10,
                swing=72,
                period_ticks=period,
                rotation=2 * index,
            )
            for index, order in enumerate(permutations(optical_tracking.PHASE_PERIODS))
            for period in order
        ]
    if profile == 'timing':
        # Two arms per start, including comparison scenes outside the gain band.
        cases = [(24, 20, 30)] * 12 + [
            (24, 15, 30),
            (24, 10, 30),
            (20, 10, 30),
            (24, 20, 80),
            (24, 20, 120),
            (24, 20, 200),
            (255, 20, 30),
            (255, 15, 30),
        ]
        return [
            TimingScene(
                gray=g, fps=f, fragment=b, scale=COMPACT[b], budget_ms=5300, timing_enabled=arm
            )
            for i, (g, f, b) in enumerate(cases)
            for arm in ((True, False) if i % 2 else (False, True))
        ]
    if profile == 'shutter':
        return [
            ShutterScene(
                swing=72 if period else 0,
                period_ticks=period,
                gray=24,
                fps=20,
                budget_ms=30000,
                scale=8,
                x=-145,
                y=10,
                request_lines=lines,
                request_gain=gain,
            )
            for period in (72, 0)
            for lines, gain in (
                optical_tracking.SHUTTERS if period else reversed(optical_tracking.SHUTTERS)
            )
        ]
    if profile == 'motion':
        return [
            MotionScene(
                swing=72 if period else 0,
                position_hz=hz,
                period_ticks=period,
                gray=g,
                fps=f,
                budget_ms=30000,
                scale=8,
                x=-145,
                y=10,
            )
            for g in (255, 24)
            for f in (10, 20)
            for hz, period in optical_tracking.CYCLES
        ]
    if profile == 'tracking':
        return [
            TrackingScene(swing=s, gray=g, fps=f, budget_ms=30000, scale=scale, x=x, y=y)
            for scale, x, y in ((11, -128, 0), (8, -145, 10))
            for g in (255, 24)
            for f in (10, 20)
            for s in (0, 24, 72)
        ]
    if profile == 'mixed':
        return [
            Scene(gray=g, fps=f)
            for g, f in ((255, 10), (255, 15), (24, 10), (255, 20), (255, 10), (24, 15))
        ]
    if profile == 'exposure':
        return [
            ExposureScene(gray=gray, fps=fps, ae_target=target)
            for gray, fps in ((255, 20), (24, 10), (24, 20), (20, 10))
            for target in (0, 16, 24, 32)
        ]
    if profile == 'arrival':
        return [Scene(scale=s, budget_ms=30000) for s in (3, 4, 11)]
    if profile == 'smoke':
        address = Scene('address', scale=13, fps=1)
        return [
            address,
            Scene('seedqr', scale=14, gray=24, fps=1),
            Scene(fps=15),
            Scene(gray=24),
            Scene(fragment=120, scale=7),
            Scene(fragment=200, scale=6, gray=24),
            Scene('address', scale=13, gray=0, fps=1, budget_ms=1200),
            address,
        ]
    if profile == 'density':
        return [
            Scene(fragment=b, scale=scale, gray=g, fps=f)
            for b, scale in COMPACT.items()
            for g in (255, 24)
            for f in (10, 15, 20)
        ]
    if profile == 'framing':
        return [
            Scene(fragment=b, scale=scale, gray=g, x=x, budget_ms=4000)
            for b, large in ((30, 14), (80, 10), (120, 9), (200, 8))
            for g in (255, 24)
            for scale, x in ((large, -128), (large, -148), (COMPACT[b], -128))
        ] + [Scene(scale=13, y=y, budget_ms=4000) for y in (-32, 32)]
    raise ValueError('Unknown sweep')


@cache
def deck(case, fragment, *, mixed=False):
    import bench_fixtures as fx
    import optical_scan_test as scans

    parts = fx.payloads(case, fragment, mixed=mixed)
    grids = list(fx.render(parts))
    hashes = [optical_trial.digest(p.encode()) for p in parts]
    if case == 'ur-psbt':
        expected = scans.PSBT.parse(scans.fixture_psbt()).serialize()
    elif case == 'seedqr':
        expected = ' '.join(scans.SEED).encode()
    else:
        expected = scans.ADDRESS.encode()
    return grids, hashes, optical_trial.digest(expected)


def schedule(profile, repeats):
    for n in range(repeats):
        cells = scenes(profile, n)
        if profile in ('panel', 'panel-app', 'panel-step'):
            for scene in cells:
                yield n + 1, scene, 200 + 17 * (n % 4)
            continue
        # Reverse on alternate passes and shift the launch relative to the symbol clock.
        for i, scene in enumerate(reversed(cells) if n % 2 else cells):
            if profile == 'timing':
                yield n + 1, scene, 192 + (37 * (i // 2) + 17 * n) % 172
                continue
            if profile == 'phase':
                yield n + 1, scene, 200 + 17 * ((n + scene.rotation // 2) % 6)
                continue
            phase = n + i if profile == 'mixed' else n
            yield n + 1, scene, 200 + 17 * (phase % 6)


def measure(command, request, expected):
    output = subprocess.run(
        command,
        input=json.dumps(request),
        text=True,
        stdout=subprocess.PIPE,
        check=True,
        timeout=request['budget_ms'] / 1000 + 35,
    )
    reply = json.loads(output.stdout)
    writes, skipped = reply['writes'], reply['skipped']
    if type(writes) is not int or type(skipped) is not int or writes < 1 or skipped != 0:
        raise ValueError('Invalid or skipped source writes')
    if request.get('probe') == 'arrival':
        result = optical_arrival.report(reply['result'])
    elif request.get('probe') in optical_tracking.READER_PROBES:
        result = optical_tracking.report(reply['result'])
        if request['probe'] in optical_tracking.METER_PROBES:
            result.update(optical_tracking.shutter_report(reply['result'], request))
    else:
        if 'ae_target' in request and (
            type(reply['result'].get('ae_target')) is not int
            or reply['result']['ae_target'] != request['ae_target']
        ):
            raise ValueError('Bench did not confirm the requested AE setpoint')
        result = optical_trial.verify(
            reply['result'], request['case'], len(request['grids']), request['budget_ms'], expected
        )
        if request.get('probe') == 'panel-app':
            manual = bool(request['request_lines'])
            if reply['result'].get('manual') is not manual or (
                manual
                and (result['exposure_lines'], result['gain_code'], result['frame_lines'])
                != (request['request_lines'], request['request_gain'], 1360)
            ):
                raise ValueError('Bench did not confirm the panel exposure')
        if 'timing_enabled' in request:
            result.update(optical_trial.verify_timing(reply['result'], request['timing_enabled']))
    return dict(source_writes=writes, skipped_slots=skipped, **result)


def validate_override(profile, ae_target):
    if ae_target is not None:
        if profile in (
            'arrival',
            'exposure',
            *optical_tracking.READER_PROBES,
            'phase',
            'timing',
            'panel-app',
            'panel-step',
        ):
            raise ValueError(f'{profile} uses its own exposure settings')
        optical_trial.validate_target(ae_target)


def run(profile, repeats, stream, command, *, ae_target=None, matrix=None):
    validate_override(profile, ae_target)
    writer = None
    failures = 0
    for n, scene, settle in schedule(profile, repeats):
        grids, hashes, expected = deck(scene.case, scene.fragment, mixed=profile == 'mixed')
        size = len(grids[0].splitlines())
        settings = asdict(scene)
        if ae_target is not None:
            settings['ae_target'] = ae_target
        row = dict(
            run=n,
            **settings,
            settle_ms=settle,
            symbols=len(grids),
            modules=size,
            active_px=(size - 8) * scene.scale,
        )
        if profile == 'mixed':
            row['profile'] = profile
        if matrix is not None:
            row.update(
                optical_map.clearance(
                    matrix, size, scene.scale, scene.x, scene.y, settings.get('swing', 0)
                )
            )
        if command:
            request = dict(**settings, grids=grids, hashes=hashes, settle_ms=settle)
            if profile in ('arrival', *optical_tracking.READER_PROBES, 'phase', 'panel-app'):
                request['probe'] = profile
            elif profile == 'panel-step':
                request['probe'] = 'panel'
            row.update(measure(command, request, expected))
            if profile in ('smoke', 'mixed') and row['outcome'] != (
                'verified' if scene.gray else 'no_matches'
            ):
                failures += 1
        if writer is None:
            writer = csv.DictWriter(stream, row.keys(), lineterminator='\n')
            writer.writeheader()
        writer.writerow(row)
        stream.flush()
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        'profile',
        choices=(
            'smoke',
            'density',
            'framing',
            'arrival',
            'exposure',
            'mixed',
            'tracking',
            'motion',
            'shutter',
            'panel',
            'panel-app',
            'panel-step',
            'phase',
            'timing',
        ),
    )
    parser.add_argument('--repeats', type=int, choices=range(1, 11), default=1)
    parser.add_argument('--ae-target', type=int, help='Temporary AE setpoint, 0 or 8–200')
    parser.add_argument(
        '--field-map', type=Path, help='Estimate framing from a recent camera:map JSON'
    )
    parser.add_argument('--output', type=Path, help='Create a new CSV, defaults to stdout')
    parser.add_argument('--runner', nargs=argparse.REMAINDER, help='Command plus args, put last')
    args = parser.parse_args()
    if args.runner == []:
        parser.error('Specify the bench_session.py command after --runner')
    try:
        validate_override(args.profile, args.ae_target)
        matrix = None
        if args.field_map:
            matrix = json.loads(args.field_map.read_text())['model']['matrix']
            if len(matrix) != 3 or any(len(row) != 3 for row in matrix):
                raise ValueError('Expected a 3×3 field map')
            optical_map.clearance(matrix, 41, 11, -128, 0)
    except (ValueError, KeyError, TypeError, OSError) as error:
        parser.error(str(error))
    options = dict(ae_target=args.ae_target, matrix=matrix)
    if args.output:
        with args.output.open('x', newline='') as stream:
            failures = run(args.profile, args.repeats, stream, args.runner, **options)
    else:
        failures = run(args.profile, args.repeats, sys.stdout, args.runner, **options)
    if failures:
        raise SystemExit(f'{failures} {args.profile} trials failed')


if __name__ == '__main__':
    main()
