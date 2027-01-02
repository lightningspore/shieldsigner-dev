# SPDX-License-Identifier: MIT
"""Moving public deck checks without needing the monitor or camera."""

import sys
from dataclasses import asdict
from pathlib import Path
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import bench_session as session
import optical_tracking as tracking
import optical_sweep as sweep


class TrackingTests(unittest.TestCase):
    def setUp(self):
        grids = []
        for i in range(24):
            bits = f'{i:041b}'
            grids.append('\n'.join([bits] * 41))
        self.request = dict(
            **asdict(sweep.TrackingScene(swing=72, budget_ms=30000)),
            probe='tracking',
            grids=grids,
            hashes=[f'{i:064x}' for i in range(24)],
            settle_ms=200,
        )

    def test_fixed_duration_and_exact_two_slot_motion(self):
        scenes = sweep.scenes('tracking')
        self.assertEqual(len(scenes), 24)
        self.assertEqual({(s.scale, s.x, s.y) for s in scenes}, {(11, -128, 0), (8, -145, 10)})
        for swing in (0, 24, 72):
            with patch.object(
                session.bench_fb, 'sequence', side_effect=lambda grid, s, x, **k: [(grid, x)]
            ):
                code, frames = session.prepare(dict(self.request, swing=swing))
            self.assertIn('COUNT=96\n', code)
            self.assertEqual([grid for grid, _ in frames], self.request['grids'])
            self.assertEqual([x for _, x in frames], ([-128 - swing] * 2 + [-128 + swing] * 2) * 6)
        for change in (
            dict(swing=True),
            dict(swing=-1),
            dict(swing=73),
            dict(fragment=80),
            dict(ae_target=16),
        ):
            with self.assertRaises(ValueError):
                session.prepare(dict(self.request, **change))

    def test_motion_keeps_symbol_rate_and_turns_inside_mapped_bounds(self):
        scenes = sweep.scenes('motion')
        self.assertEqual(len(scenes), 20)
        self.assertEqual(
            {(s.gray, s.fps) for s in scenes}, {(g, f) for g in (24, 255) for f in (10, 20)}
        )
        for scene in scenes:
            request = dict(self.request, **asdict(scene), probe='motion')
            with patch.object(
                session.bench_fb, 'sequence', side_effect=lambda grid, s, x, **k: [(grid, x)]
            ):
                code, frames = session.prepare(request)
            self.assertIn('COUNT=96\n', code)
            ticks = scene.position_hz // scene.fps
            self.assertEqual(
                [g for g, _ in frames], [g for g in request['grids'] for _ in range(ticks)]
            )
            xs = [x - scene.x for _, x in frames]
            self.assertEqual((min(xs), max(xs)), (-scene.swing, scene.swing))
            period = scene.period_ticks
            if scene.position_hz == 20:
                self.assertEqual(xs, [72, 36, -36, -72, -36, 36] * (len(xs) // 6))
            elif period:
                self.assertEqual(len(xs) % period, 0)
                self.assertEqual(xs, xs[:period] * (len(xs) // period))
                self.assertEqual(xs[: period : period // 4], [0, 72, 0, -72])
                self.assertTrue(all(abs(a - b) <= 36 for a, b in zip(xs, xs[1:] + xs[:1])))

    def test_motion_refuses_mistimed_or_unmapped_paths(self):
        request = dict(self.request, probe='motion', period_ticks=24, position_hz=60)
        for change in (
            {'position_hz': 20},
            {'position_hz': 60.0},
            {'period_ticks': 0},
            {'period_ticks': True},
            {'period_ticks': 17},
            {'fps': 15},
            {'swing': 24},
        ):
            with self.assertRaises(ValueError):
                session.prepare(dict(request, **change))
        with self.assertRaises(ValueError):
            sweep.validate_override('motion', 16)

    def test_shutter_pairs_cover_moving_and_stationary_controls(self):
        cells = sweep.scenes('shutter')
        self.assertEqual(len(cells), 16)
        for moving, still in zip(cells[:8], reversed(cells[8:])):
            self.assertEqual((moving.period_ticks, still.period_ticks), (72, 0))
            self.assertEqual((moving.swing, still.swing), (72, 0))
            self.assertEqual(moving.request_lines, still.request_lines)
            self.assertEqual(moving.request_gain, still.request_gain)
            self.assertEqual(
                moving.request_lines * moving.request_gain, 4386816 if moving.request_lines else 0
            )
        request = {**self.request, **asdict(cells[1]), 'probe': 'shutter'}
        with patch.object(session.bench_fb, 'sequence', return_value=[None]):
            code, frames = session.prepare(request)
            self.assertIn(
                "PREVIEW={'focus_meter': True, 'exposure_lines': 1224, 'gain_code': 3584}", code
            )
            self.assertEqual(len(frames), 72)
            auto, _ = session.prepare({**request, **asdict(cells[0])})
            self.assertIn("PREVIEW={'focus_meter': True}", auto)
        for change in (
            dict(request_lines=1224.0),
            dict(request_gain=0),
            dict(request_lines=408),
            dict(request_lines=True),
            dict(probe='motion'),
            dict(ae_target=18),
        ):
            with self.assertRaises(ValueError):
                session.prepare(dict(request, **change))
        with self.assertRaises(ValueError):
            sweep.validate_override('shutter', 16)

    def test_shutter_summary_requires_every_frame_and_excludes_startup_from_meter(self):
        request = dict(request_lines=408, request_gain=10752)
        data = dict(
            rows=[[0, 0, 0, 408, 10752, 0, 30, 40 if i < 48 else 90, 150] for i in range(96)],
            meters=[[i + 1, 33333, 10000, 8192] + [0] * 6 + [1] for i in range(96)],
            focus=[[i + 1, 390, 439, i, i + 1, i + 2, i + 3] for i in range(96)],
        )
        with self.assertRaises(ValueError):
            tracking.shutter_report(dict(data, focus=[]), request)
        self.assertEqual(
            tracking.shutter_report(data, request),
            dict(
                lines=408,
                gain=10752,
                exposure_us=10000,
                ae_mean_q8=8192,
                luma_mean=90,
                luma_span=120,
                awb_red_q8=390,
                awb_blue_q8=439,
                focus_v1=71.5,
                focus_v2=72.5,
                focus_h1=73.5,
                focus_h2=74.5,
            ),
        )
        data['rows'][0][4] = 128
        with self.assertRaises(ValueError):
            tracking.shutter_report(data, request)
        auto = dict(request_lines=0, request_gain=0)
        with self.assertRaises(ValueError):
            tracking.shutter_report(data, auto)
        for meter in data['meters']:
            meter[10] = 0
        self.assertEqual(tracking.shutter_report(data, auto)['gain'], 10752)
        data['meters'].pop()
        with self.assertRaises(ValueError):
            tracking.shutter_report(data, auto)

    def test_per_hit_times_and_misses(self):
        data = dict(
            rows=[[i * 33, 0, 0, 0, 0, (24 if i % 2 else 0)] for i in range(96)],
            readers=[
                [i + 1, (3 if i % 2 else 0), 0, 0, 0, 0, 100, 300 if i % 2 else 1100]
                for i in range(96)
            ],
            hits=48,
            first_hit_ms=33,
            longest_miss_streak=1,
            tail_fps=30,
            tail_matches_per_s=15,
            tail_stage_medians=dict(raw_wait_us=20, isp_us=110, feedback_us=80),
            blue_hits=48,
        )
        summary = tracking.report(data)
        self.assertEqual(summary['symbol_trace'], '.X' * 48)
        self.assertEqual(summary['median_hit_other_us'], 200)
        self.assertEqual(summary['distinct'], 1)
        data['rows'][0][5] = 25
        with self.assertRaises(ValueError):
            tracking.report(data)
        data['rows'][0][5] = 1
        with self.assertRaises(ValueError):
            tracking.report(data)
