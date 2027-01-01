# SPDX-License-Identifier: MIT
"""Controlled reappearance probes without USB or a physical display."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import optical_arrival as arrival


class ArrivalTest(unittest.TestCase):
    def test_only_second_half_of_verified_deck_visible(self):
        request = dict(
            case='ur-psbt',
            hashes=[f'{i:064x}' for i in range(24)],
            fragment=30,
            gray=255,
            fps=10,
            budget_ms=30000,
        )
        deck = [bytes([i]) for i in range(24)]
        code, frames = arrival.prepare(request, deck)
        self.assertEqual(frames, [b'\xff'] * 12 + deck[12:])
        self.assertIn('machine.last_reset() is None', code)
        self.assertIn('COUNT=240', code)
        self.assertIn('METER=True', code)
        for change in (dict(gray=200), dict(fps=20), dict(hashes=['x'] * 24), dict(fragment=80)):
            with self.assertRaises(ValueError):
                arrival.prepare(dict(request, **change), deck)

    def test_measurement_includes_first_read_and_counts_timeouts(self):
        rows = [[50 + i * 33, 12, 9, 400, 128, 0, 100, 110, 120] for i in range(arrival.COUNT)]
        with self.assertRaisesRegex(ValueError, 'No measurable'):
            arrival.report(rows)
        # A single dark frame, two hits and one failure. Ignore the incomplete tail.
        for begin, end in [(7, 8), (25, 53), (87, 112), (135, 170), (230, 240)]:
            for r in rows[begin:end]:
                r[6] = 30
        rows[25][5] = 13
        rows[89][5] = 24
        rows[160][5] = 15
        self.assertEqual(
            arrival.report(rows),
            dict(frames=240, arrivals=3, acquired=2, max_ms=75, delays_ms='9 75 miss'),
        )
        with self.assertRaises(ValueError):
            arrival.report(rows[:-1])
        for col, value in ((5, 1), (5, 25), (6, 122), (0, 50), (2, -1)):
            bad = [r.copy() for r in rows]
            bad[1][col] = value
            with self.assertRaises(ValueError):
                arrival.report(bad)
