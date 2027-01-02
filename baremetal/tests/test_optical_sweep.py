# SPDX-License-Identifier: MIT
"""Bench orchestration and schedule tests without a display or connected Pico."""

import csv
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import bench_session as bench
import optical_sweep as sweep


class SweepTest(unittest.TestCase):
    def setUp(self):
        self.request = dict(
            case='address',
            grids=['\n'.join(['0' * 41] * 41)],
            hashes=['a' * 64],
            scale=14,
            x=-128,
            y=0,
            gray=255,
            fps=1,
            settle_ms=200,
            budget_ms=1000,
        )

    def test_exact_scale_and_bounds(self):
        code, frames = bench.prepare(self.request)
        self.assertIn("CASE='address'", code)
        self.assertEqual([len(frame) for frame in frames], [bench.SIZE])
        for change in (
            dict(scale=15),
            dict(x=-226),
            dict(y=14),
            dict(fps=0),
            dict(fps=21),
            dict(gray=256),
            dict(settle_ms=-1),
            dict(grids=[]),
            dict(grids=['bad']),
            dict(grids=self.request['grids'] * 2),
            dict(scale=True),
        ):
            with self.assertRaises(ValueError):
                bench.prepare(dict(self.request, **change))

    def test_restore_on_failure_and_vt_switch(self):
        file = MagicMock()
        file.__enter__.return_value.fileno.return_value = 5
        for stays in (True, False):
            with (
                patch('builtins.open', return_value=file),
                patch.object(bench, 'active', side_effect=[True, stays]),
                patch.object(bench.fcntl, 'flock'),
                patch.object(bench, 'SIZE', 4),
                patch.object(bench.os, 'pread', return_value=b'orig'),
                patch('pathlib.Path.read_text', side_effect=['1024,600', '32', '4096']),
                patch.object(bench, 'write_frame') as write,
            ):
                with self.assertRaisesRegex(RuntimeError, 'failed scan'):
                    with bench.display():
                        raise RuntimeError('failed scan')
                if stays:
                    write.assert_called_once_with(5, b'orig')
                else:
                    write.assert_not_called()

    def test_play_skips_late_frames(self):
        with (
            patch.object(bench, 'ThreadPoolExecutor') as pool,
            patch.object(bench.time, 'monotonic', side_effect=[0, 0, 0.11, 0.34]),
            patch.object(bench.time, 'sleep'),
        ):
            future = pool.return_value.__enter__.return_value.submit.return_value
            future.done.side_effect = [False, True]
            future.result.return_value = 'done'
            seen = []
            report = bench.play(seen.append, 'ABCD', 10, 100, lambda: None)
            self.assertEqual(seen, list('ABD'))
            self.assertEqual(report, dict(result='done', writes=3, skipped=1))
            with patch.object(sweep.subprocess, 'run') as run:
                run.return_value.stdout = json.dumps(report)
                with self.assertRaisesRegex(ValueError, 'skipped source'):
                    sweep.measure(['bench'], self.request, None)

    def test_setpoint_confirmation_rejects_old_runners_and_wrong_target(self):
        self.assertEqual(len(sweep.scenes('exposure')), 16)
        request = dict(self.request, ae_target=0)
        code, _ = bench.prepare(request)
        self.assertIn('OPTICAL_AE_TARGET=0\n', code)
        for info in ({}, {'ae_target': False}, {'ae_target': 16}):
            with patch.object(sweep.subprocess, 'run') as run:
                run.return_value.stdout = json.dumps(dict(result=info, writes=1, skipped=0))
                with self.assertRaisesRegex(ValueError, 'setpoint'):
                    sweep.measure(['bench'], request, None)

    def test_timing_pairs_and_readback_confirmation(self):
        plan = list(sweep.schedule('timing', 2))
        self.assertEqual(len(plan), 80)
        self.assertEqual(len({delay for _, _, delay in plan[:24]}), 12)
        for row, other in zip(plan[::2], plan[1::2]):
            self.assertEqual(row[2], other[2])
            self.assertNotEqual(row[1].timing_enabled, other[1].timing_enabled)
            self.assertEqual(row[1].fragment, other[1].fragment)
            self.assertEqual(row[1].gray, other[1].gray)
            self.assertEqual(row[1].fps, other[1].fps)
        self.assertEqual(
            [scene.timing_enabled for _, scene, _ in plan[:4]], [False, True, True, False]
        )
        with self.assertRaises(ValueError):
            bench.prepare(dict(self.request, timing_enabled=False))
        request = dict(self.request, case='ur-psbt', timing_enabled=False)
        code, _ = bench.prepare(request)
        self.assertIn('OPTICAL_TIMING=False\n', code)
        compile(code, 'timing', 'exec')
        with (
            patch.object(sweep.subprocess, 'run') as run,
            patch.object(sweep.optical_trial, 'verify') as verify,
        ):
            for enabled, total in [
                (None, 1360),
                (0, 1360),
                (True, 1360),
                (False, None),
                (False, 1408),
            ]:
                info = dict(
                    timing_enabled=enabled,
                    timing_frame=0,
                    timing_ms=0,
                    timing_gain=0,
                    frame_lines=total,
                )
                verify.return_value = dict(frame_lines=total)
                run.return_value.stdout = json.dumps(dict(result=info, writes=1, skipped=0))
                with self.assertRaisesRegex(ValueError, 'scan timing'):
                    sweep.measure(['bench'], request, None)
            verify.return_value = dict(frame_lines=1360)
            info['frame_lines'] = 1360
            run.return_value.stdout = json.dumps(dict(result=info, writes=1, skipped=0))
            self.assertEqual(sweep.measure(['bench'], request, None)['frame_lines'], 1360)

    def test_panel_app_requires_confirmation_of_the_requested_exposure(self):
        request = dict(self.request, probe='panel-app', request_lines=680, request_gain=6451)
        snapshot = dict(exposure_lines=680, gain_code=6451, frame_lines=1360)
        with (
            patch.object(sweep.subprocess, 'run') as run,
            patch.object(sweep.optical_trial, 'verify') as verify,
        ):
            for manual, change in (
                (None, {}),
                (False, {}),
                (1, {}),
                (True, dict(frame_lines=1408)),
                (True, dict(exposure_lines=681)),
                (True, dict(gain_code=6450)),
            ):
                verify.return_value = dict(snapshot, **change)
                run.return_value.stdout = json.dumps(
                    dict(result=dict(manual=manual), writes=1, skipped=0)
                )
                with self.subTest(manual=manual, change=change), self.assertRaisesRegex(
                    ValueError, 'panel exposure'
                ):
                    sweep.measure(['bench'], request, None)
            verify.return_value = snapshot
            self.assertEqual(sweep.measure(['bench'], request, None)['exposure_lines'], 680)
            request.update(request_lines=0, request_gain=0)
            with self.assertRaisesRegex(ValueError, 'panel exposure'):
                sweep.measure(['bench'], request, None)
            run.return_value.stdout = json.dumps(
                dict(result=dict(manual=False), writes=1, skipped=0)
            )
            verify.return_value = dict(snapshot, frame_lines=1408)
            self.assertEqual(sweep.measure(['bench'], request, None)['frame_lines'], 1408)

    def test_schedule_and_no_implicit_execution(self):
        density = list(sweep.schedule('density', 2))
        self.assertEqual(len(density), 48)
        self.assertEqual(len(set(row[1] for row in density)), 24)
        for forward, reverse in zip(density[:24], reversed(density[24:])):
            self.assertEqual(forward[1], reverse[1])
            self.assertNotEqual(forward[2], reverse[2])
        self.assertEqual(len(sweep.scenes('framing')), 26)
        stream = io.StringIO()
        with (
            patch.object(sweep, 'deck', return_value=(self.request['grids'], [], '')),
            patch.object(sweep, 'measure') as measure,
        ):
            self.assertEqual(sweep.run('smoke', 1, stream, None), 0)
            measure.assert_not_called()
            measure.return_value = dict(outcome='verified')
            self.assertEqual(sweep.run('smoke', 1, io.StringIO(), ['test']), 1)
        plan = list(csv.DictReader(io.StringIO(stream.getvalue())))
        self.assertEqual(len(plan), 8)
        self.assertEqual(plan[-2]['gray'], '0')
        self.assertEqual(plan[-1]['case'], 'address')

    def test_ae_override_applies_to_plan_and_bench(self):
        for profile in ('arrival', 'exposure', 'tracking', 'timing'):
            with self.assertRaises(ValueError):
                sweep.run(profile, 1, io.StringIO(), None, ae_target=16)
        with self.assertRaises(ValueError):
            sweep.run('density', 1, io.StringIO(), None, ae_target=7)
        with (
            patch.object(sweep, 'deck', return_value=(self.request['grids'], [], '')),
            patch.object(sweep, 'measure', return_value={}) as measure,
        ):
            plan = io.StringIO()
            sweep.run('density', 1, plan, ['bench'], ae_target=16)
            self.assertEqual(measure.call_count, 24)
            for call in measure.call_args_list:
                self.assertEqual(call.args[1]['ae_target'], 16)
            self.assertEqual(
                {r['ae_target'] for r in csv.DictReader(plan.getvalue().splitlines())}, {'16'}
            )
