"""Exercise the gallery recovery loop with simulated card and LCD traffic."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch


class GalleryRecoveryTest(TestCase):
    def test_gallery_recovery(self):
        path = Path(__file__).resolve().parents[1] / 'micropython/full_pico_gallery.py'
        spec = importlib.util.spec_from_file_location('gallery', path)
        gallery = importlib.util.module_from_spec(spec)
        display = SimpleNamespace(
            init=lambda _: None,
            fill=lambda _: None,
            blit=lambda *args: None,
            status=lambda: {'gpio_ddr_high': 24, 'gpio_ddr_low': 0},
        )
        machine = SimpleNamespace(console_status=lambda: {'usb_only': True})
        with patch.dict("sys.modules", display=display, machine=machine):
            spec.loader.exec_module(gallery)
        gallery.time = SimpleNamespace(sleep_ms=lambda _: None)
        commands = []

        def simulated(op, seq):
            commands.append(op)
            if op == 0x400 + 60:
                raise OSError('Interrupted transfer')
            if op == 99:
                raise ValueError('Late frame')
            if op == 101:
                answer = responses.pop(0)
                if answer < 0:
                    raise OSError('Missing status')
                return answer, b''
            if op == 98:
                return 0, bytes(
                    [
                        59,
                        220,
                        24,
                        255,
                        129,
                        145,
                        254,
                        31,
                        195,
                        128,
                        115,
                        200,
                        33,
                        19,
                        102,
                        5,
                        3,
                        99,
                        81,
                        0,
                        2,
                        80,
                    ]
                )
            if op == 353:
                return 0, bytes([24, 16, 255, 77, 0, 254, 0])
            if op == 0x300:
                return 0, bytes([0, 225, 1, 96, 128])
            if op == 0x301:
                return 0, bytes([0, 0, 2, 144, 0, 146])
            pcb = 0 if op % 2 else 64
            return 0, bytes([0, pcb, 82]) + bytes(80) + bytes([144, 0, pcb ^ 82 ^ 144])

        gallery.exchange = simulated
        responses = [1, -1, 1]
        gallery.load()
        assert not gallery.blocked and commands[-5:] == [0x43C, 99, 101, 99, 101]
        responses = [1, 0, -1, 0]
        gallery.load()
        assert gallery.blocked and commands.count(98) == 2
        responses = [2]
        gallery.load()
        assert not gallery.blocked and commands.count(98) == 2
        responses = [1, 1]
        gallery.load()
        assert not gallery.blocked and commands.count(98) == 3

        print('@@RECOVERY_PASS')
