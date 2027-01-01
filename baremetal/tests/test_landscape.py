# SPDX-License-Identifier: MIT
"""Public fixture and USB evidence checks, without a device or compiler."""

import sys
from pathlib import Path
from unittest import TestCase

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'simulator'))
try:
    import compare
    import desktop
    import parity
finally:
    sys.path.pop(0)


class Landscape(TestCase):
    def test_fixture(self):
        frame = desktop.sample_frame(desktop.TARGET)
        self.assertEqual(len(frame), 460800)
        self.assertEqual(set(frame[307200:]), {128})
        self.assertEqual(set(frame[:307200]), {16, 128, 235})
        compile(compare.script(), 'gate.py', 'exec')
        compile(parity.pico_script(), 'parity_gate.py', 'exec')

    def test_browser_replay_evidence(self):
        expected = {'home': 'a' * 64, 'approval': 'b' * 64}
        rows = ['@@FRAME ' + name + ' ' + digest for name, digest in expected.items()]
        end = ['@@PARITY_END', '@@CONSOLE_DONE ' + 'e' * 24]
        log = '\r\n'.join(rows + end)
        self.assertTrue(all(row['match'] for row in parity.compare(expected, log).values()))
        changed = parity.compare(expected, log.replace('b' * 64, 'c' * 64))
        self.assertFalse(changed['approval']['match'])
        for broken in (log[:-1], log + log, log + '\nTraceback', '\n'.join(rows[::-1] + end)):
            with self.assertRaises(ValueError):
                parity.compare(expected, broken)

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
