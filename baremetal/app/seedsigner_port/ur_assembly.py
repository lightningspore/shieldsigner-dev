# SPDX-License-Identifier: MIT
"""Order-independent assembly for the scanner's multipart Uniform Resources.

Keep UR parsing, Bytewords, fragment selection and the message checksum in
the attributed UR2 package. This adapter changes only the receiving side.
"""

from .ur2.crc32 import bit_length
from .ur2.fountain_decoder import FountainDecoder, InvalidChecksum
from .ur2.fountain_utils import choose_fragments
from .ur2.ur_decoder import URDecoder as OriginalURDecoder
from .ur2.utils import crc32_int

# Bound the quadratic coefficient storage. At 512 source fragments the
# raw coefficient masks take at most 32 KiB, plus integer/object overhead.
# Larger decks use the original receiver and its original part-count cap.
MAX_COLUMNS = 512


class _Assembly(FountainDecoder):
    def __init__(self):
        super().__init__()
        self._rows = {}
        self._pivots = 0
        self._mixed = 0

    def _store(self, pivot, mask, data):
        self._rows[pivot] = (mask, data)
        if mask == pivot:
            self._mixed &= ~pivot
            self.received_part_indexes.add(bit_length(pivot) - 1)
        else:
            self._mixed |= pivot

    def _insert(self, mask, data):
        # Store one row per independent fragment. Each pivot is a single
        # bit present in exactly one row, so elimination order is immaterial.
        pending = mask & self._pivots
        while pending:
            bit = pending & -pending
            pending ^= bit
            other, value = self._rows[bit]
            mask ^= other
            data ^= value
        if not mask:
            # Duplicate, dependent or contradictory. Do not change any row.
            return False

        pivot = mask & -mask
        # Clear the new pivot from earlier rows. A solved fragment cannot
        # contain this bit. An all-systematic scan never enters this loop.
        pending = self._mixed
        while pending:
            bit = pending & -pending
            pending ^= bit
            other, value = self._rows[bit]
            if other & pivot:
                self._store(bit, other ^ mask, value ^ data)
        self._store(pivot, mask, data)
        self._pivots |= pivot
        return True

    def receive_part(self, part):
        if (
            self.is_complete()
            or part.seq_num < 1
            or not 0 < part.message_len <= part.seq_len * len(part.data)
        ):
            return False
        if part.seq_len > MAX_COLUMNS:
            return super().receive_part(part)
        if not self.validate_part(part):
            return False
        indexes = choose_fragments(part.seq_num, part.seq_len, part.checksum)
        self.last_part_indexes = frozenset(indexes)
        self.processed_parts_count += 1
        mask = 0
        for index in indexes:
            mask |= 1 << index
        # Use the interpreter's integer XOR for whole fragment bodies.
        # Fixed-width conversion below restores leading zeroes.
        if not self._insert(mask, int.from_bytes(part.data, 'big')):
            return False
        if len(self._rows) == part.seq_len:
            # Every coefficient column is now a pivot, so every row is
            # a single source fragment. Remove padding before the CRC.
            message = bytearray()
            for index in range(part.seq_len):
                value = self._rows[1 << index][1]
                block = value.to_bytes(self.expected_fragment_len, 'big')
                remaining = self.expected_message_len - len(message)
                message.extend(block if remaining >= len(block) else block[:remaining])
            if crc32_int(message) == self.expected_checksum:
                self.result = bytes(message)
            else:
                self.result = InvalidChecksum()
        return True

    def estimated_percent_complete(self, weight_mixed_frames=False):
        if not self._rows:
            return super().estimated_percent_complete(weight_mixed_frames)
        return len(self._rows) / self.expected_part_count()


class URDecoder(OriginalURDecoder):
    """Use the platform's assembly policy with the original UR wire format."""

    def __init__(self):
        super().__init__()
        self.fountain_decoder = _Assembly()

    def estimated_percent_complete(self, weight_mixed_frames=False):
        if self.is_success():
            return 1
        return super().estimated_percent_complete(weight_mixed_frames)

    def receive_part(self, text):
        accepted = super().receive_part(text)
        if self.is_failure():
            # The app interprets is_complete() as a ready-to-use UR.
            # Never route a failed checksum as a payload. Allow a clean retry.
            self.__init__()
            return False
        return accepted
