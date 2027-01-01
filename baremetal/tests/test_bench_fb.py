"""Check the console helper's layout and input validation without a VT."""

import importlib.util
from pathlib import Path
from unittest import TestCase

tools = Path(__file__).resolve().parents[1] / 'tools'
spec = importlib.util.spec_from_file_location('bench_fb', tools / 'bench_fb.py')
fb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fb)


class FramebufferTest(TestCase):
    def test_centered(self):
        grid = (tools / 'bench-qr.txt').read_text().splitlines()
        frame = fb.render(grid, 1024, 600)
        self.assertEqual(len(frame), 1024 * 600 * 4)
        self.assertEqual(frame[:4], bytes([255]) * 4)
        for y, row in enumerate(grid):
            for x, bit in enumerate(row):
                offset = ((4 + y * 16 + 8) * 1024 + 216 + x * 16 + 8) * 4
                self.assertEqual(frame[offset], 0 if bit == '1' else 255)

    def test_invalid(self):
        for rows in ([], ['0'] * 21, ['X' * 21] * 21, ['0' * 33] * 33):
            with self.assertRaises(ValueError):
                fb.render(rows, 32, 32)

    def test_offset(self):
        rows = ['1' * 37] * 37
        frame = fb.render(rows, 1024, 600, 14, -95)
        start = (41 * 1024 + 158) * 4
        self.assertEqual(frame[start - 4 : start + 4], bytes([255]) * 4 + bytes(4))
        for x in (-254, 254):
            with self.assertRaises(ValueError):
                fb.render(rows, 1024, 600, 14, x)

    def test_sequence(self):
        grid = (tools / 'bench-qr.txt').read_text().strip()
        frames = fb.sequence(grid + '\n\n' + grid[::-1], 14, -140)
        self.assertEqual(len(frames), 2)
        self.assertNotEqual(*frames)
        with self.assertRaises(ValueError):
            fb.sequence('\n\n'.join([grid] * 33), 14, -140)
        with self.assertRaises(ValueError):
            fb.sequence(grid + '\n\ninvalid', 14, -140)

    def test_levels(self):
        grid = (tools / 'bench-qr.txt').read_text().strip()
        (original,) = fb.sequence(grid, 14, -140)
        (dim,) = fb.sequence(grid, 14, -140, 7, 40)
        self.assertEqual(dim, original.translate(bytes.maketrans(b'\x00\xff', bytes([7, 40]))))
        (blank,) = fb.sequence(grid, 14, -140, 0, 0)
        self.assertFalse(any(blank))
        for pair in ((-1, 0), (0, 256), (50, 49)):
            with self.assertRaises(ValueError):
                fb.sequence(grid, 14, -140, *pair)
