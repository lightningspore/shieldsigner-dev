# SPDX-License-Identifier: MIT
# PUBLIC fixtures only. Prefix with tools/optical_replay.py --gate.
import gc
import hashlib
import machine
from seedsigner_port.decode_platform import dependency
from seedsigner_port.ur2.ur_decoder import URDecoder as Reference

Scanner = dependency('seedsigner.helpers.ur2.ur_decoder', 'URDecoder')
assert Scanner is not Reference
assert machine.last_reset() is None


def decode(receiver, parts, digest, trace):
    decoder = receiver()
    previous = 0
    for i, char in enumerate(trace):
        pos = ALPHABET.find(char) + 1
        if not pos or pos == previous:
            continue
        assert decoder.receive_part(parts[pos - 1])
        previous = pos
        if decoder.is_complete():
            assert decoder.is_success()
            assert hashlib.sha256(bytes(decoder.result_message().cbor)).hexdigest() == digest
            return i + 1, 1
    return 0, decoder.estimated_percent_complete()


total = 0
for texts, expected, required, samples in DECKS:
    for index, trace, earliest, independent in samples:
        gc.collect()
        original, _ = decode(Reference, texts, expected, trace)
        current, progress = decode(Scanner, texts, expected, trace)
        assert current == earliest and (not original or earliest and original >= earliest)
        assert abs(progress * required - independent) < 0.001
        print('@@ASSEMBLY', index, len(trace), independent, required, original, current)
        total += 1
assert total and machine.last_reset() is None
print('@@PASS ur-assembly', total)
