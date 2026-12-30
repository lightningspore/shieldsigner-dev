"""Bench menu checks without access to the host console or input devices."""

import importlib.util
from pathlib import Path
from unittest import TestCase

tools = Path(__file__).resolve().parents[1] / 'tools'
spec = importlib.util.spec_from_file_location('bench_touch', tools / 'bench_touch.py')
ui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ui)


class TouchTest(TestCase):
    def test_primary_contact(self):
        touch = ui.Touch()
        for event in [(1, 330, 1), (3, 0, 820), (3, 1, 150), (0, 0, 0), (0, 0, 0), (1, 330, 0)]:
            self.assertIsNone(touch.feed(*event, 1))
        self.assertEqual(touch.feed(0, 0, 0, 1.25), (820, 150, 0.25))
        self.assertIsNone(touch.feed(0, 0, 0, 2))

    def test_ignore_drag_or_lost_input(self):
        for interrupt in [(3, 0, 750), (0, 3, 0)]:
            touch = ui.Touch(960, 32)
            for event in [(1, 330, 1), (0, 0, 0), interrupt, (0, 0, 0), (1, 330, 0), (0, 0, 0)]:
                self.assertIsNone(touch.feed(*event, 2))

    def test_rotation(self):
        m = ui.Menu()
        for turn in range(4):

            def tap(x, y, duration=0):
                px, py = [(x, y), (319 - y, x), (319 - x, 599 - y), (y, 599 - x)][turn]
                return m.tap(704 + px, py, duration)

            wide = turn % 2
            w = 600 if wide else 320
            self.assertEqual(m.rotation, turn)
            self.assertIsNone(m.tap(380, 300))
            for i in range(6):
                x, y = (100 + 200 * (i % 3), 109 + 70 * (i // 3)) if wide else (160, 105 + 62 * i)
                self.assertEqual(tap(x, y), 'restart')
                self.assertEqual(m.choice, i)
                cy = 261 if wide else 500
                initial = m.panel()
                tap(w // 2 - 115, cy)
                self.assertNotEqual(m.panel(), initial)
                tap(w // 2 + 115, cy)
                self.assertEqual(m.panel(), initial)
                tap(w // 2, cy)
                self.assertEqual(m.paused, i < 2)
                if i >= 2:
                    self.assertEqual(m.size, 0)
                    tap(w // 2, cy)
                    tap(w // 2, cy)
            self.assertIsNone(tap(w - 46, 35, 1))
            self.assertEqual(tap(w - 46, 35, 2), 'exit')
            self.assertEqual(tap(w - 116, 35), 'rotate')
        self.assertEqual(m.rotation, 0)
