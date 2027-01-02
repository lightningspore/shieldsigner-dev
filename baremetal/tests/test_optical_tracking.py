# SPDX-License-Identifier: MIT
"""Moving public deck checks without needing the monitor or camera."""

import math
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

    def test_phase_sweep_balances_periods_and_keeps_three_ticks_per_symbol(self):
        schedule = list(sweep.schedule('phase', 1))
        self.assertEqual(len(schedule), 18)
        orders = set()
        for i in range(6):
            block = schedule[3 * i : 3 * i + 3]
            self.assertEqual({cell.rotation for _, cell, _ in block}, {2 * i})
            self.assertEqual({delay for _, _, delay in block}, {200 + 17 * i})
            order = tuple(cell.period_ticks for _, cell, _ in block)
            self.assertEqual(sorted(order), [68, 72, 76])
            orders.add(order)
        self.assertEqual(len(orders), 6)

        for _, cell, delay in schedule[-3:]:
            request = dict(self.request, **asdict(cell), probe='phase')
            request['settle_ms'] = delay
            code, frames = session.prepare(request)
            self.assertIn('OPTICAL_TIMING=True', code)
            self.assertNotIn('COUNT=96', code)
            p = cell.period_ticks
            self.assertEqual(len(frames), {68: 1224, 72: 72, 76: 1368}[p])
            self.assertEqual(len(frames.frames), 24)
            # Include both extremes and the deck wrap. Check the whole
            # raster against independent rendering at its actual offset.
            for t in (0, 1, 2, 3, p // 4, p * 3 // 4, 71, 72, 73, len(frames) - 1):
                grid = request['grids'][(10 + t // 3) % 24]
                dx = round(72 * math.sin(math.tau * t / p))
                (expected,) = session.bench_fb.sequence(grid, 8, -145 + dx, light=24, offset_y=10)
                self.assertEqual(frames[t % len(frames)], expected)
            with self.assertRaises(IndexError):
                frames[len(frames)]
            del frames

    def test_phase_is_a_bounded_application_trial(self):
        cell = sweep.scenes('phase')[0]
        request = dict(self.request, **asdict(cell), probe='phase')
        for change in (
            dict(rotation=-1),
            dict(rotation=True),
            dict(rotation=24),
            dict(period_ticks=0),
            dict(period_ticks=68.0),
            dict(swing=71),
            dict(x=300),
            dict(fps=10),
            dict(position_hz=20),
            dict(position_hz=60.0),
            dict(timing_enabled=False),
            dict(request_lines=816),
            dict(ae_target=16),
            dict(fragment=80),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                tracking.PhaseFrames(dict(request, **change), [None] * 24)
        with self.assertRaises(ValueError):
            sweep.validate_override('phase', 16)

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

    def test_panel_sweep_has_four_balanced_passes(self):
        plan = list(sweep.schedule('panel', 4))
        self.assertEqual(len(plan), 72)
        for n in range(4):
            cells = plan[18 * n : 18 * n + 18]
            self.assertEqual(
                {(i, c.rotation, d) for i, c, d in cells}, {(n + 1, 3 * n, 200 + 17 * n)}
            )
            self.assertEqual(
                {(c.period_ticks, c.request_lines) for _, c, _ in cells},
                {(p, l) for p in (0, 72, 76) for l in (340, 408, 612, 680, 816, 1224)},
            )
            for _, c, _ in cells:
                self.assertEqual(c.request_gain, round(4386816 / c.request_lines))
        with self.assertRaises(ValueError):
            sweep.validate_override('panel', 16)

    def test_panel_half_and_full_cycle_use_rolling_rasters_and_meter(self):
        for _, cell, delay in sweep.schedule('panel', 2):
            if cell.rotation != 3 or cell.request_lines != 680:
                continue
            request = {**self.request, **asdict(cell), 'probe': 'panel', 'settle_ms': delay}
            code, frames = session.prepare(request)
            self.assertIn(
                "PREVIEW={'focus_meter': True, 'exposure_lines': 680, 'gain_code': 6451}", code
            )
            self.assertIn('COUNT=96', code)
            self.assertEqual(len(frames), 1368 if cell.period_ticks == 76 else 72)
            for tick in (0, 3, 19, 71, 72, len(frames) - 1):
                x = -145 + round(cell.swing * math.sin(math.tau * tick / (cell.period_ticks or 1)))
                grid = request['grids'][(3 + tick // 3) % 24]
                (expected,) = session.bench_fb.sequence(grid, 8, x, light=24, offset_y=10)
                self.assertEqual(frames[tick % len(frames)], expected)
            del frames
        for change in (
            dict(request_gain=6452),
            dict(request_lines=0, request_gain=0),
            dict(timing_enabled=True),
            dict(rotation=1),
            dict(period_ticks=68),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                session.prepare(dict(request, **change))

    def test_panel_step_holds_the_middle_position_without_changing_the_deck(self):
        plan = list(sweep.schedule('panel-step', 4))
        self.assertEqual(len(plan), 24)
        for i in range(0, len(plan), 2):
            n, first, delay = plan[i]
            other, second, delay2 = plan[i + 1]
            self.assertEqual((n, delay), (other, delay2))
            self.assertEqual(first.hold_position, n % 2 == 0)
            self.assertEqual(
                asdict(first) | {'hold_position': not first.hold_position}, asdict(second)
            )
            self.assertEqual((first.period_ticks, first.rotation), (72, 3 * (n - 1)))
        for _, cell, delay in plan[-2:]:
            request = dict(self.request, **asdict(cell))
            request.update(probe='panel', settle_ms=delay)
            code, frames = session.prepare(request)
            self.assertEqual(len(frames), 72)
            self.assertIn('COUNT=96', code)
            for j in (0, 5, 11, 12, 18, 23):
                grid = request['grids'][(j + 9) % 24]
                # Adjacent sine samples can round to the same pixel near a turn.
                for offset in range(3):
                    position = 3 * j + (1 if cell.hold_position else offset)
                    x = -145 + round(72 * math.sin(math.tau * position / 72))
                    (expected,) = session.bench_fb.sequence(grid, 8, x, light=24, offset_y=10)
                    self.assertEqual(frames[3 * j + offset], expected)
            del frames
        for change in (dict(hold_position=1), dict(period_ticks=76), dict(probe='panel-app')):
            with self.assertRaises(ValueError):
                tracking.PhaseFrames(dict(request, **change), [None] * 24)
        with self.assertRaises(ValueError):
            sweep.validate_override('panel-step', 16)

    def test_panel_app_balances_controls_and_holds_dense_deck_still(self):
        plan = list(sweep.schedule('panel-app', 4))
        self.assertEqual(len(plan), 48)
        for period in (72, 0, 76):
            group = [(n, c, d) for n, c, d in plan if c.period_ticks == period]
            self.assertEqual(len(group), 16)
            for i in range(4):
                self.assertEqual({c.request_lines for _, c, _ in group[i::4]}, {0, 1224, 680, 408})
            for n, c, d in group:
                self.assertEqual((c.rotation, d), (3 * (n - 1), 200 + 17 * (n - 1)))
                expected = 4386816 if period else 4773600
                self.assertEqual(
                    c.request_gain, round(expected / c.request_lines) if c.request_lines else 0
                )
            n, cell, delay = group[-1]
            count = 24 if period else 15
            request = dict(self.request, **asdict(cell))
            request.update(
                probe='panel-app',
                settle_ms=delay,
                grids=request['grids'][:count],
                hashes=request['hashes'][:count],
            )
            code, frames = session.prepare(request)
            self.assertTrue(
                code.startswith(f'OPTICAL_SHUTTER=({cell.request_lines}, {cell.request_gain})\n')
            )
            self.assertIn('c.camera.backend = saved_backend', code)
            self.assertNotIn('COUNT=96', code)
            self.assertEqual(len(frames), {0: 45, 72: 72, 76: 1368}[period])
            if not period:
                for t in (0, 2, 3, 17, 18, 44):
                    grid = request['grids'][(9 + t // 3) % 15]
                    (expected,) = session.bench_fb.sequence(grid, 7, -128, light=24)
                    self.assertEqual(frames[t], expected)
            del frames
        with self.assertRaises(ValueError):
            sweep.validate_override('panel-app', 16)
        for change in (
            dict(request_gain=True),
            dict(request_gain=1234),
            dict(request_lines=408.0),
            dict(request_lines=816, request_gain=5376),
            dict(budget_ms=6000),
            dict(fragment=120),
            dict(period_ticks=0),
            dict(timing_enabled=False),
            dict(rotation=1),
            dict(hashes=request['hashes'][:-1]),
            dict(ae_target=16),
        ):
            with patch.object(session.bench_fb, 'sequence', return_value=[None] * 24), self.subTest(
                change=change
            ), self.assertRaises(ValueError):
                session.prepare(dict(request, **change))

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
