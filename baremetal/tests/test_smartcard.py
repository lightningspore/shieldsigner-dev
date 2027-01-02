# SPDX-License-Identifier: MIT
"""SC1 serial framing, app selection and fail-closed removal behavior."""

import hashlib
import sys
import unittest
from functools import reduce
from operator import xor
from pathlib import Path
from unittest.mock import patch

sys.path.append(str(Path(__file__).resolve().parents[1] / 'app'))
from seedsigner_port import smartcard as sc


def checked(data):
    return data + bytes([reduce(xor, data)])


def frame(seq, data=b'', kind=0x80, state=0, extra=0, error=0, slot=0):
    return checked(bytes((3, 6, kind, len(data), 0, 0, 0, slot, seq, state, error, extra)) + data)


def block(pcb, data):
    return checked(bytes([0, pcb, len(data)]) + data)


class Bridge:
    def __init__(self):
        self.ops = []
        self.atr = sc.ATR
        self.status = 1
        self.apps = {}
        self.mutate = lambda op, seq, r: r
        self.reader = sc.Reader(self.transfer, lambda ms: None)

    def transfer(self, op, seq):
        self.ops.append(op)
        if seq != len(self.ops) % 256:
            raise AssertionError('CCID sequence')
        if op in (sc.STATUS, sc.OFF):
            reply = frame(seq, kind=0x81, state=self.status, extra=1)
        elif op == sc.ON:
            reply = frame(seq, self.atr)
        elif op == sc.SET_T1:
            reply = frame(seq, sc.PARAMETERS, kind=0x82, extra=1)
        elif op == sc.IFSD:
            self.pcb = 0
            reply = frame(seq, b'\x00\xe1\x01\x60\x80')
        else:
            if op in (sc.CINEMA, sc.GALLERY, 0x310, 0x311, 0x314, 0x315):
                data = self.apps.get(op, sc.MISSING)
            elif op in (0x312, 0x313):
                data = self.apps[op]
            elif 0x400 <= op <= 0x52B:
                data = bytes([op & 0xFF]) * 80 + sc.OK
            else:
                raise AssertionError('Unexpected operation')
            reply = frame(seq, block(self.pcb, data))
            self.pcb ^= 0x40
        return self.mutate(op, seq, reply)


START = [sc.STATUS, sc.ON, sc.SET_T1, sc.IFSD]
END = [sc.OFF, sc.STATUS]
SCAN = [0x310, 0x311, sc.CINEMA, 0x314]


class ReaderTest(unittest.TestCase):
    def setUp(self):
        self.b = Bridge()
        self.reader = self.b.reader

    def test_discovery(self):
        for mask in range(16):
            b = Bridge()
            b.apps = {op: sc.OK for i, op in enumerate(SCAN) if mask & (1 << i)}
            b.mutate = lambda op, seq, r: b'\x50\x00' + r
            self.assertEqual(
                b.reader.identify(),
                {
                    'wallets': tuple(name for i, name in enumerate(sc.WALLETS) if mask & (1 << i)),
                    'movie': bool(mask & 4),
                    'picture': bool(mask & 8),
                    'incomplete': False,
                },
            )
            self.assertEqual(b.ops, START + SCAN + END)
            self.assertFalse(b.reader.blocked)

    def test_fresh_wallet_check_only_exposes_version_and_setup(self):
        head = bytes([0, 12, 0, 5])
        for select, name in ((0x310, 'SeedKeeper'), (0x315, 'Satochip')):
            for raw, setup in (
                (head + b'abcdef\x01raw' + sc.OK, True),
                (head + b'abcdef\x00raw' + sc.OK, False),
                (head + b'abcdef\xffraw' + sc.OK, None),
                (head + sc.OK, None),
                (bytes(3) + sc.OK, None),
                (b'\x69\x85', None),
            ):
                b = Bridge()
                b.apps = {select: bytes(13) + sc.OK, 0x312: raw}
                expected = {'protocol': '0.12', 'version': '0.5', 'setup': setup}
                self.assertEqual(
                    b.reader.wallet_info(name), expected if raw.startswith(head) else None
                )
                self.assertEqual(b.ops, START + [select, 0x312] + END)
                self.assertFalse(b.reader.blocked)

    def test_card_swap_stops_before_wallet_status(self):
        self.b.apps = dict.fromkeys(SCAN, sc.OK)
        self.assertEqual(self.reader.identify()['wallets'], sc.WALLETS)
        self.b.apps.clear()
        for name, select in (('SeedKeeper', 0x310), ('Satochip', 0x315)):
            with self.assertRaisesRegex(sc.CardError, 'unavailable'):
                self.reader.wallet_info(name)
            self.assertEqual(self.b.ops[-7:], START + [select] + END)
        before = list(self.b.ops)
        with self.assertRaises(sc.CardError):
            self.reader.wallet_info('unknown')
        self.assertEqual(self.b.ops, before)

    def test_wait_extension_preserves_sequence_and_never_replays(self):
        def exchange(op, seq):
            self.b.ops.append(op)
            if op in (0x311, 0x601):
                m = 1 if op == 0x311 else 59
                return frame(seq, block(0xC3, bytes([m])))
            if op == 0x63B:
                self.b.pcb ^= 0x40
                return frame(seq, block(0x40, sc.OK))
            self.b.ops.pop()
            return self.b.transfer(op, seq)

        self.reader.transfer = exchange
        self.assertEqual(self.reader.identify()['wallets'], ('Satochip',))
        self.assertEqual(self.b.ops, START + SCAN[:2] + [0x601, 0x63B] + SCAN[2:] + END)
        self.assertFalse(self.reader.blocked)

    def test_wait_extension_bounds_and_shutdown(self):
        for data in (b'', b'\0', b'<', b'\x01\x01', b'\x01'):
            b = Bridge()

            def exchange(op, seq):
                if op in (0x310, 0x601):
                    b.ops.append(op)
                    return frame(seq, block(0xC3, data))
                return b.transfer(op, seq)

            b.reader.transfer = exchange
            with self.assertRaisesRegex(sc.CardError, 'wait request'):
                b.reader.identify()
            echoes = sc.MAX_WTX if data == b'\x01' else 0
            self.assertEqual(b.ops, START + [0x310] + [0x601] * echoes + END)
            self.assertFalse(b.reader.blocked)

    def test_failed_selection_is_not_absence(self):
        self.b.apps[0x310] = b'\x69\x85'
        with self.assertRaisesRegex(sc.CardError, 'inconclusive'):
            self.reader.identify()
        self.assertEqual(self.b.ops, START + [0x310] + END)

    def test_select_failure_can_still_identify_second_wallet(self):
        for sw in (b'\x69\x99', b'\x6e\x00'):
            b = Bridge()
            b.apps = {0x310: sw, 0x311: bytes(18) + sc.OK, sc.CINEMA: sc.OK}
            found = b.reader.identify()
            self.assertEqual(found['wallets'], ('Satochip',))
            self.assertTrue(found['movie'] and found['incomplete'])
            self.assertEqual(b.ops, START + SCAN + END)

    def test_select_failure_then_missing_is_inconclusive(self):
        self.b.apps[0x310] = b'\x69\x99'
        with self.assertRaisesRegex(sc.CardError, 'inconclusive'):
            self.reader.identify()
        self.assertEqual(self.b.ops, START + SCAN + END)

    def test_mute_or_other_profile_never_receives_apdus(self):
        for atr in (b'', b'other card', sc.ATR[:-1], sc.ATR + b'x', None):
            b = Bridge()
            if atr is None:
                b.mutate = lambda op, seq, r: (
                    frame(seq, state=0x41, error=0xFE) if op == sc.ON else r
                )
            else:
                b.atr = atr
            with self.assertRaises(sc.CardError):
                b.reader.identify()
            self.assertEqual(b.ops, START[:2] + END)
            self.assertFalse(b.reader.blocked)

    def test_no_activation_when_slot_empty_or_active(self):
        self.b.status = 2
        with self.assertRaises(sc.CardError):
            self.reader.identify()
        self.assertEqual(self.b.ops, [sc.STATUS])
        self.b.status = 0
        with self.assertRaises(sc.PowerUnknown):
            self.reader.identify()
        self.assertNotIn(sc.ON, self.b.ops)
        self.assertTrue(self.reader.blocked)

    def test_validate_both_layers_before_accepting_data(self):
        for fault in (
            lambda s, r: -4,
            lambda s, r: r[:-1],
            lambda s, r: r + b'x',
            lambda s, r: bytes([0]) + r[1:],
            lambda s, r: r[:-1] + bytes([r[-1] ^ 1]),
            lambda s, r: frame(s - 1, r[12:-1]),
            lambda s, r: frame(s, r[12:-1], slot=1),
            lambda s, r: frame(s, r[12:-1], state=0x80),
            lambda s, r: frame(s, r[12:-1], extra=1),
            lambda s, r: frame(s, r[12:-1], kind=0x81),
            lambda s, r: frame(s, r[12:-2] + bytes([r[-2] ^ 1])),
            lambda s, r: frame(s, block(0x40, sc.OK)),
            lambda s, r: frame(s, block(0x20, sc.OK)),
            lambda s, r: frame(s, block(0, bytes(97))),
            lambda s, r: frame(s, block(0, b'x')),
        ):
            b = Bridge()
            b.mutate = lambda op, seq, r: fault(seq, r) if op == 0x310 else r
            with self.assertRaises(sc.CardError):
                b.reader.identify()
            self.assertEqual(b.ops, START + [0x310] + END)

    def test_interrupted_read_and_late_power_off_ack(self):
        for fault in (OSError, KeyboardInterrupt):
            b = Bridge()
            b.apps[sc.CINEMA] = sc.OK

            def mutate(op, seq, r):
                if op == 0x43C:
                    raise fault()
                return -4 if op == sc.OFF else r

            b.mutate = mutate
            with self.assertRaises(sc.CardError if fault is OSError else KeyboardInterrupt):
                b.reader.read_media(sc.CINEMA)
            self.assertEqual(b.ops[-3:], [0x43C] + END)
            self.assertFalse(b.reader.blocked)

    def test_lost_status_locks_out_read_until_shutdown_only_retry(self):
        self.b.mutate = lambda op, seq, r: (
            frame(seq - 1, kind=0x81, state=1) if op == sc.STATUS and seq != 1 else r
        )
        with self.assertRaises(sc.PowerUnknown):
            self.reader.identify()
        self.assertTrue(self.reader.blocked)
        before = self.b.ops[:]
        self.assertEqual(before[-6:], END * 3)
        with self.assertRaises(sc.PowerUnknown):
            self.reader.read_media(sc.CINEMA)
        self.assertEqual(self.b.ops, before)
        self.b.mutate = lambda op, seq, r: r
        self.assertTrue(self.reader.power_down())
        self.assertEqual(self.b.ops, before + END)
        self.assertFalse(self.reader.blocked)

    def test_swap_reselects_and_fails_before_first_read(self):
        self.b.apps[sc.CINEMA] = sc.OK
        self.assertTrue(self.reader.identify()['movie'])
        self.b.apps.clear()
        with self.assertRaises(sc.CardError):
            self.reader.read_media(sc.CINEMA)
        self.assertEqual(self.b.ops[-7:], START + [sc.CINEMA] + END)

    def test_complete_read_and_ccid_sequence_wrap(self):
        for op, count in ((sc.CINEMA, 300), (sc.GALLERY, 121)):
            b = Bridge()
            b.apps[op] = sc.OK
            expected = b''.join(bytes([i % 256]) * 80 for i in range(count))
            progress = []
            with patch.dict(sc.MEDIA[op][1], {hashlib.sha256(expected).hexdigest(): 'Fixture'}):
                result = b.reader.read_media(op, lambda done, n: progress.append((done, n)))
            self.assertEqual(result, ('Fixture', expected))
            self.assertEqual(b.ops, START + [op] + list(range(0x400, 0x400 + count)) + END)
            self.assertEqual(progress[-1], (count, count))
            self.assertFalse(b.reader.blocked)

    def test_unrecognized_data_fails_after_shutdown(self):
        self.b.apps[sc.GALLERY] = sc.OK
        with self.assertRaisesRegex(sc.CardError, 'Unrecognized'):
            self.reader.read_media(sc.GALLERY)
        self.assertFalse(self.reader.blocked)
        self.assertEqual(self.b.ops[-2:], END)
