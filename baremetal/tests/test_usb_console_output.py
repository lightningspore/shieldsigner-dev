# SPDX-License-Identifier: MIT
"""Keep interrupted app output separate from the following gate."""

from pathlib import Path
from unittest import TestCase
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from usb_console import execution_output


class ConsoleOutput(TestCase):
    def test_interrupted_previous_app(self):
        raw = bytearray(
            b'Traceback (most recent call last)\r\nKeyboardInterrupt\r\n>>> paste mode; '
            b"Ctrl-C to cancel\r\n=== print('hello')\nprint('@@CONSOLE_DONE abc')\n\r\n"
            b'hello\r\n@@CONSOLE_DONE abc\r\n>>> '
        )
        self.assertEqual(
            execution_output(raw, 'abc').strip(), b'hello\r\n@@CONSOLE_DONE abc\r\n>>>'
        )

    def test_current_traceback(self):
        failure = b'Traceback (most recent call last)\r\nAssertionError\r\n>>> '
        for prefix in (b"paste mode\nprint('@@CONSOLE_DONE abc')\n", b'paste mode\n=== \r\n'):
            self.assertIn(failure, execution_output(prefix + failure, 'abc'))
