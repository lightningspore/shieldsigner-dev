# SPDX-License-Identifier: MIT
"""Scanner assembly tests using the unchanged UR2 encoder and public bytes."""

import random
import sys
import unittest
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1] / 'app'))
from seedsigner_port.decode_platform import dependency
from seedsigner_port.decode_qr import DecodeQR, DecodeQRStatus
from seedsigner_port.ur2.fountain_decoder import MAX_SEQ_LEN
from seedsigner_port.ur2.fountain_encoder import FountainEncoder, Part
from seedsigner_port.ur2.fountain_utils import choose_fragments
from seedsigner_port.ur2.ur import UR
from seedsigner_port.ur2.ur_decoder import URDecoder as Reference
from seedsigner_port.ur2.ur_encoder import UREncoder
from seedsigner_port.ur2.utils import crc32_int
from seedsigner_port.ur_assembly import MAX_COLUMNS, URDecoder
from urtypes.bytes import Bytes


def add_independent(basis, indexes):
    # Independent reference using sets, the largest index first, and no payloads.
    remaining = set(indexes)
    while remaining:
        largest = max(remaining)
        if largest not in basis:
            basis[largest] = remaining
            return
        remaining ^= basis[largest]


def encoded(part):
    return UREncoder.encode_part('bytes', part).upper()


class AssemblyTests(unittest.TestCase):
    def test_platform_mapping_and_single(self):
        self.assertIs(dependency('seedsigner.helpers.ur2.ur_decoder', 'URDecoder'), URDecoder)
        self.assertIsNot(Reference, URDecoder)
        cbor = Bytes(b'PUBLIC').to_cbor()
        d = URDecoder()
        self.assertFalse(d.receive_part('ur:bytes/abcd'))
        self.assertTrue(d.receive_part(UREncoder.encode(UR('bytes', cbor))))
        self.assertEqual(d.result_message().cbor, cbor)
        self.assertEqual(d.estimated_percent_complete(), 1)

    def test_mixed_only_shuffled_streams_finish_at_first_sufficient_frame(self):
        rng = random.Random(7051)
        for count in (3, 8, 12, 17, 31, 33, 67):
            data = rng.randbytes(12 * count - 2)
            enc = FountainEncoder(data, 12)
            self.assertEqual(enc.seq_len(), count)
            # Include delayed originals at the end to guarantee a full set.
            parts = [enc.next_part() for _ in range(count * 3)]
            for _ in range(5):
                seq = parts[count:]
                rng.shuffle(seq)
                seq.extend(parts[:count])
                basis = {}
                d = URDecoder()
                for p in seq:
                    indexes = choose_fragments(p.seq_num, count, p.checksum)
                    add_independent(basis, indexes)
                    self.assertTrue(d.receive_part(encoded(p)))
                    self.assertEqual(d.last_part_indexes(), set(indexes))
                    for weighted in (False, True):
                        self.assertEqual(d.estimated_percent_complete(weighted), len(basis) / count)
                    self.assertEqual(d.is_complete(), len(basis) == count)
                    if d.is_complete():
                        break
                    self.assertTrue(d.receive_part(encoded(p).lower()))
                    self.assertEqual(d.estimated_percent_complete(), len(basis) / count)
                self.assertEqual(d.result_message().cbor, data)
                self.assertEqual(d.received_part_indexes(), set(range(count)))

    def test_scanner_entry_point_duplicates_foreign_headers_and_retry(self):
        cbor = Bytes(b'\x00\xff' * 45).to_cbor()
        encoder = FountainEncoder(cbor, 19)
        parts = [encoder.next_part() for _ in range(encoder.seq_len())]
        first = parts[0]
        d = DecodeQR()
        self.assertEqual(d.add_data(encoded(first)), DecodeQRStatus.PART_COMPLETE)
        progress = d.get_percent_complete()
        for foreign in (
            first,
            Part(2, first.seq_len, len(cbor), first.checksum ^ 1, first.data),
            Part(2, first.seq_len, len(cbor) - 1, first.checksum, first.data),
            Part(2, first.seq_len, len(cbor), first.checksum, first.data + b'0'),
            Part(2, MAX_COLUMNS + 1, len(cbor), first.checksum, first.data),
        ):
            d.add_data(encoded(foreign))
            self.assertFalse(d.is_complete)
            self.assertEqual(d.get_percent_complete(True), progress)
        # Well-formed Bytewords, wrong body. Never hand the app a checksum
        # exception in place of a UR, even when every column is present.
        last = parts[-1]
        changed = bytes([last.data[0] ^ 1]) + last.data[1:]
        bad = Part(last.seq_num, last.seq_len, last.message_len, last.checksum, changed)
        for p in parts[1:-1] + [bad]:
            d.add_data(encoded(p))
        self.assertFalse(d.is_complete)
        self.assertEqual(d.get_percent_complete(), 0)
        for p in reversed(parts):
            status = d.add_data(encoded(p))
        self.assertEqual(status, DecodeQRStatus.COMPLETE)
        self.assertEqual(d.decoder.result_message().cbor, cbor)

    def test_boundaries_leading_zeroes_padding_and_fallback(self):
        for count in (32, MAX_COLUMNS - 1, MAX_COLUMNS, MAX_COLUMNS + 1):
            data = (b'\x00\xff\x00' * count)[:-1]
            d = URDecoder()
            for i in reversed(range(count)):
                body = data[i * 3 : i * 3 + 3].ljust(3, b'\x00')
                p = Part(i + 1, count, len(data), crc32_int(data), body)
                self.assertTrue(d.receive_part(encoded(p)))
            self.assertEqual(bytes(d.result_message().cbor), data)
            self.assertEqual(len(d.fountain_decoder._rows), count if count <= MAX_COLUMNS else 0)

    def test_bounds_do_not_latch_an_impossible_message(self):
        assembly = URDecoder().fountain_decoder
        for p in (
            Part(0, 2, 1, 0, b'a'),
            Part(1, 2, 3, 0, b'a'),
            Part(1, 2, 0, 0, b'a'),
            Part(1, 2, 1, 0, b''),
            Part(1, MAX_SEQ_LEN + 1, 1, 0, b'a'),
        ):
            self.assertFalse(assembly.receive_part(p))
            self.assertIsNone(assembly.expected_part_indexes)
            self.assertEqual(assembly.estimated_percent_complete(), 0)
