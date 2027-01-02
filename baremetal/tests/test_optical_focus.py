# SPDX-License-Identifier: MIT
"""Frame alignment and masking on public focus traces, without the board."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import optical_focus as focus


class FocusTests(unittest.TestCase):
    def test_lag_direction_ties_and_fixed_denominators(self):
        trace = [0, 1] * 48
        self.assertEqual(focus.separation(trace, trace, 0), 1.0)
        self.assertEqual(focus.separation(trace, trace, -1), 0.0)
        self.assertEqual(focus.separation([3] * 96, trace, 1), 0.5)
        shifted = [1, 1, 0, 0] * 24
        values = shifted[1:] + [0]
        self.assertEqual(focus.separation(values, shifted, -1), 1.0)
        self.assertEqual(focus.separation(values, shifted, 1), 0.0)
        with self.assertRaises(ValueError):
            focus.separation(values, [0] * 96, 0)
        masked = focus.mask([3] * 96, [1] * 96, 0)
        self.assertEqual(masked, [1] * 2 + [0] * 23 + [1] * 71)

    def test_frame_and_symbol_association(self):
        with focus.evidence() as (scans, samples):
            row = next(scans)
            data = [next(samples) for _ in range(96)]
        for col in (0, 1, 2):
            bad = data[0].copy()
            bad[col] += 1
            with self.assertRaises(ValueError):
                focus.frames(row, iter([bad] + data[1:]), 1)
        with self.assertRaises(ValueError):
            focus.frames(row, iter(data[:-1]), 1)
        with self.assertRaises(ValueError):
            focus.frames(dict(row, focus_h1='0'), iter(data), 1)

    def test_stationary_lag_reverses_the_ranking(self):
        with focus.evidence() as (scans, data):
            hits_lost = [0, 0]
            for i, row in enumerate(scans, 1):
                trace, planes = focus.frames(row, data, i)
                if not int(row['period_ticks']):
                    for j, offset in enumerate((-1, 0)):
                        reduced = focus.mask(planes['v1'], trace, offset)
                        hits_lost[j] += reduced.count(0) - trace.count(0)
            self.assertEqual(i, 27)
            self.assertIsNone(next(data, None))
            self.assertEqual(hits_lost, [206, 34])
