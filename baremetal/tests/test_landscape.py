# SPDX-License-Identifier: MIT
"""Public fixture and USB evidence checks, without a device or compiler."""

import sys
from pathlib import Path
from unittest import TestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'simulator'))
try:
    import compare
    import desktop
finally:
    sys.path.pop(0)


class Landscape(TestCase):
    def test_fixture(self):
        frame = desktop.sample_frame(desktop.TARGET)
        self.assertEqual(len(frame), 460800)
        self.assertEqual(set(frame[307200:]), {128})
        self.assertEqual(set(frame[:307200]), {16, 128, 235})
        compile(compare.script(), 'gate.py', 'exec')

    def test_evidence(self):
        expected = {'home-scan': 'a' * 64, 'preview': 'b' * 64}
        log = '\n'.join(
            [
                '@@BOOT_HOME ' + expected['home-scan'],
                '@@PASS original-boot-entry-splash-development-warning-home 5120',
                '@@PASS ui-wake-home',
                '@@LANDSCAPE home-scan ' + expected['home-scan'],
                '@@LANDSCAPE preview ' + expected['preview'],
                '@@LANDSCAPE_END',
                '@@CONSOLE_DONE ' + 'e' * 24,
            ]
        )
        self.assertTrue(compare.compare(expected, log)['preview']['match'])
        self.assertFalse(
            compare.compare(expected, log.replace('b' * 64, 'd' * 64))['preview']['match']
        )
        for broken in (
            log[:-1],
            log + log,
            log.replace('@@BOOT_HOME', ''),
            log.replace('@@PASS', ''),
            log.replace('preview', 'missing'),
            log + '\nTraceback',
        ):
            with self.assertRaises(ValueError):
                compare.compare(expected, broken)
