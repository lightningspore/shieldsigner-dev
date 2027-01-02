# SPDX-License-Identifier: MIT
"""Use synthetic markers to test panel mapping and fixed-exposure sampling."""

import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import optical_map as om


def dots(angle):
    a = complex(math.cos(angle), math.sin(angle)) * 58
    b = a * 1.26j
    points = []
    for i, j in om.GRID:
        center = 315 + 243j + i * a + j * b
        points.append((109 if i == j == 0 else 38, round(center.real), round(center.imag)))
    marker = 315 + 243j + 0.65 * a - 0.4 * b
    return points + [(17, round(marker.real), round(marker.imag))]


class MapTest(unittest.TestCase):
    def test_grid_and_geometry(self):
        rows = om.target().splitlines()
        self.assertEqual(len(rows), 100)
        self.assertTrue(all(len(row) == 100 for row in rows))
        self.assertEqual(sum(row.count('1') for row in rows), 23 * 36 + 64 + 100 + 16)
        for angle in (0, 1.9, 3.14, 4.5):
            points = dots(angle)
            matched = om.identify(points[::-1])
            self.assertEqual(len(matched), 25)
            for ij, (_, x, y) in zip(om.GRID, points):
                self.assertEqual(matched[ij], complex(x, y))
        with self.assertRaises(ValueError):
            om.identify(dots(0)[:-1])
        with self.assertRaises(ValueError):
            om.identify([(30, 0, 1)] * 20)

    def test_projection(self):
        matrix = [[30, 40, 315], [-70, 20, 243], [0, 0, 1]]
        self.assertEqual(om.project(matrix, *om.CENTER), (315, 243))
        self.assertEqual(om.project(matrix, 504, 180), (305, 153))
        with self.assertRaises(ValueError):
            om.project([*matrix[:2], [1, 0, 1]], 264, 300)

    def test_sensor_clearance_includes_motion_rotation_and_quiet_zone(self):
        # Panel x increases down the sensor. 451 pixels gives an asymmetric
        # integer center. The wider jump loses part of the active QR.
        matrix = [[0, -120, 320], [120, 0, 240], [0, 0, 1]]
        self.assertEqual(
            om.clearance(matrix, 41, 11, -128, 0),
            dict(active_clearance_px=58, quiet_clearance_px=14),
        )
        self.assertEqual(
            om.clearance(matrix, 41, 11, -128, 0, 72),
            dict(active_clearance_px=-14, quiet_clearance_px=-58),
        )
        for scale, swing in [(0, 0), (15, 0), (11, 160), (11, -1)]:
            with self.assertRaises(ValueError):
                om.clearance(matrix, 41, scale, -128, 0, swing)
        with self.assertRaises(ValueError):
            om.clearance([[0, 0, math.nan], *matrix[1:]], 41, 11, -128, 0)

    def test_uniform_has_no_pattern_and_enforces_patch_bounds(self):
        request = dict(pattern='uniform', gray=24, locations=[[6, 473]] * 49)
        code, frames = om.prepare(request)
        compile(code, 'gate', 'exec')
        self.assertEqual(frames, [bytes([24]) * (1024 * 600 * 4)])
        for invalid in (
            dict(locations=[[5, 6]] * 49),
            dict(locations=[[634, 7]] * 49),
            dict(locations=[[100, 474]] * 49),
            dict(locations=[[1, 2]]),
            dict(gray=252),
            dict(pattern='bad'),
        ):
            with self.assertRaises(ValueError):
                om.prepare(dict(request, **invalid))

    def test_frame_measurement_rejects_incomplete_samples(self):
        sample = '@@OPTICAL_MAP [(12, 3, 4)]\r\n@@CONSOLE_DONE ' + 'b' * 24 + '\r\n'
        self.assertEqual(om.read_result(sample), [(12, 3, 4)])
        for bad in (sample + sample, sample[:29], sample.replace('12', 'None')):
            with self.assertRaises(ValueError):
                om.read_result(bad)
        with (
            patch.object(
                om, 'fit', return_value=dict(matrix=[[40, 0, 320], [0, 40, 240], [0, 0, 1]])
            ),
            patch.object(om, 'probe', return_value=[[0, 0, 0]] * 48),
        ):
            with self.assertRaises(ValueError):
                om.measure(['bench'])
