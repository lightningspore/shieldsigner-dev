# SPDX-License-Identifier: MIT
"""Exercise the device fixture and reject damaged serial evidence."""

import contextlib
import importlib.util
import io
import runpy
import sys
import types
from pathlib import Path
from unittest import TestCase, mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    'check_usb_stress', ROOT / 'tools/check_usb_stress.py'
)
stress = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stress)


class USBStressTests(TestCase):
    def test_serial_capture(self):
        machine = types.SimpleNamespace(console_status=dict)
        output = io.StringIO()
        with mock.patch.dict(sys.modules, machine=machine), mock.patch(
            'time.sleep_ms', create=True
        ), contextlib.redirect_stdout(output):
            runpy.run_path(str(ROOT / 'micropython/full_pico_usb_stress.py'))
        raw = output.getvalue().replace('\n', '\r\n').encode()
        self.assertEqual(stress.check(raw), 217088)
        for damaged in (
            raw[:-50],
            raw.replace(b'0002:', b'0001:'),
            raw.replace(b'AAA', b'AA', 1),
            raw + raw,
        ):
            with self.assertRaises(ValueError):
                stress.check(damaged)
