# SPDX-License-Identifier: MIT
"""Independent rectangular ramps and saved optical bench traces."""

import csv
import io
import math
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import optical_response as response
import optical_rows


def ramps(ticks, row_us):
    # A 40 ms linear rise and a 20 ms fall should cross 10–90% in 32 and 16 ms.
    half = ticks * 1000 / 60
    times = [34.5098 * i for i in range(384)]
    bands = []
    for row in response.ROWS:
        levels = []
        for time in times:
            phase = (time - 107 + (row - 675) * row_us / 1000 + half) % (2 * half) - half
            width = 40 if phase < 0 else 20
            value = min(1, max(0, 0.5 + (half / 2 - abs(phase)) / width))
            levels.append(80 + (row / 5 + 90) * value)
        bands.append(levels)
    return times, bands


class ResponseTests(unittest.TestCase):
    def test_paths_predict_different_rates_on_the_same_frame(self):
        output = io.StringIO()
        optical_rows.geometry(csv.writer(output), response.EVIDENCE / 'camera-sc3336-paths.csv.gz')
        output.seek(0)
        records = list(csv.DictReader(output))
        self.assertEqual(len(records), 30)
        self.assertEqual({row['path'] for row in records}, {'0', '1', '2'})
        for row in records:
            if row['gray'] == '0' or row['lines'] == '680':
                self.assertEqual(row['apparent_hz'], '')
            else:
                self.assertAlmostEqual(
                    float(row['expected_hz']), float(row['apparent_hz']), delta=1
                )

    def test_full_height_bands(self):
        seen = set()
        for key, axis, times, readings in optical_rows.series(
            response.EVIDENCE / 'camera-sc3336-bands.csv.gz'
        ):
            self.assertEqual(axis, 0)
            self.assertEqual(len(readings), len(times))
            self.assertEqual(len(readings[0]), 81)
            seen.add(key[:2])
        self.assertEqual(
            seen,
            {(g, l) for g in (24, 48) for l in (51, 204, 340, 408, 612, 680, 816, 1224)}
            | {(0, 204), (0, 680)},
        )

    def test_row_phase_separates_a_slow_beat_from_its_alias(self):
        times = [34.5098 * i for i in range(256)]
        beat = 60.04 - 2000 / 34.5098
        for freq in (60.04, beat):
            bands = [
                [
                    100 + 12 * math.cos(math.tau * freq * (t + r * 34.5098 / 1408) / 1000)
                    for t in times
                ]
                for r in (*response.ROWS, 792, 735, 557)
            ]
            found, row_hz, amplitude, _, _ = response.flicker(times, bands)
            self.assertAlmostEqual(found, beat, delta=0.003)
            self.assertAlmostEqual(row_hz, freq, delta=0.25)
            self.assertAlmostEqual(amplitude, 12, delta=0.2)

    def test_static_matrix(self):
        lines = (51, 102, 204, 340, 408, 544, 612, 646, 680, 714, 748, 816, 1020, 1224)
        expected = {(0, g, l) for g in (24, 48) for l in lines}
        expected.update((0, 0, l) for l in (51, 204, 340, 680, 1224))
        for meta, _, _ in response.trials(response.EVIDENCE / 'camera-sc3336-fixed.csv.gz'):
            expected.remove(meta[:3])
        self.assertFalse(expected)

    def test_different_ramp_durations_and_row_skew(self):
        for ticks in (13, 17):
            t, bands = ramps(ticks, 24.51)
            row, rise, fall = response.edges(t, bands, ticks)
            self.assertAlmostEqual(row, 24.51, delta=0.02)
            self.assertAlmostEqual(rise, 32, delta=0.5)
            self.assertAlmostEqual(fall, 16, delta=0.5)
            # Check that the uncorrected row estimate isn't just the supplied VTS.
            self.assertAlmostEqual(response.edges(*ramps(ticks, 12), ticks)[0], 12, delta=0.02)

    def test_flat_or_incomplete_transition_rejected(self):
        t, bands = ramps(17, 24.51)
        bands[3] = [45] * len(t)
        with self.assertRaisesRegex(ValueError, 'contrast'):
            response.edges(t, bands, 17)
        with self.assertRaisesRegex(ValueError, 'transition'):
            response.crossings([(0, 0.2), (3, 0.7), (6, 0.6), (9, 1)], 3)

    def test_capture_integrity(self):
        meta = (13, 24, 408, 10752, 250, 899, 0)
        data = [[i, i * 34510, i % 2, *([200000] * 8), 7400] for i in range(384)]
        response.validate(meta, data)
        for bad in (data[:-1], data[1:] + data[:1]):
            with self.assertRaises(ValueError):
                response.validate(meta, bad)
        for changed in (meta[:-1] + (1,), meta[:-2] + (10, 0), (13, 24, 408, 1024, *meta[4:])):
            with self.assertRaises(ValueError):
                response.validate(changed, data)
        for column, bad in ((1, 1), (2, 1), (3, -1), (10, 1280 * 1023 + 1), (11, 35001)):
            before = data[2][column]
            data[2][column] = bad
            with self.assertRaises(ValueError):
                response.validate(meta, data)
            data[2][column] = before

    def test_edge_matrix(self):
        expected = {
            (t, g, l)
            for t in (13, 17)
            for g in (24, 48)
            for l in (51, 102, 204, 408, 612, 816, 1224)
        }
        for meta, times, bands in response.trials(response.EVIDENCE / 'camera-sc3336-edges.csv.gz'):
            expected.remove(meta[:3])
            row, rise, fall = response.edges(times, bands, meta[0])
            self.assertTrue(15 < row < 35)
            self.assertTrue(0 < fall < rise < 60)
        self.assertFalse(expected)
