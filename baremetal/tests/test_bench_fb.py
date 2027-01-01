"""Check the console helper's layout and input validation without a VT."""

import importlib.util
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

tools = Path(__file__).resolve().parents[1] / 'tools'
spec = importlib.util.spec_from_file_location('bench_fb', tools / 'bench_fb.py')
fb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fb)


class FramebufferTest(TestCase):
    def test_animation_cadence_and_late_writes(self):
        for frames, late, expected in (
            ([b'A'], False, b'A'),
            ([b'A', b'B'], False, b'AB' * 10),
            ([b'A', b'B'], True, b'A' + b'AB' * 9),
        ):
            now = 0.0
            seen = []

            def sleep(delay):
                nonlocal now
                now += delay

            def write(fd, frame, offset):
                seen.append(frame)
                if late and len(seen) == 1:
                    sleep(0.12)
                return len(frame)

            with (
                patch.object(fb.time, 'monotonic', lambda: now),
                patch.object(fb.time, 'sleep', sleep),
                patch.object(fb.os, 'pwrite', write),
                patch.object(fb.os, 'pread', lambda *args: seen[-1]),
            ):
                self.assertEqual(fb.play(7, frames, 1, 20), (len(expected), int(late)))
            self.assertEqual(b''.join(seen), expected)
            self.assertAlmostEqual(now, 1)

    def test_failed_framebuffer_readback(self):
        with patch.object(fb.os, 'pwrite', return_value=1), patch.object(
            fb.os, 'pread', return_value=b'B'
        ):
            with self.assertRaises(RuntimeError):
                fb.play(7, [b'A'], 1, 20)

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

    def test_offsets_include_the_whole_grid(self):
        grid = '\n'.join(['1' * 41] * 41)
        for y, top in ((-13, 0), (13, 26)):
            (frame,) = fb.sequence(grid, 14, -225, 3, 27, offset_y=y)
            self.assertEqual(frame[::4096], bytes([27] * top + [3] * 574 + [27] * (26 - top)))
        for y in (-14, 14):
            with self.assertRaises(ValueError):
                fb.sequence(grid, 14, -225, offset_y=y)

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
