# SPDX-License-Identifier: MIT
"""Replay ordered public UR camera reads, separately from capture and QR recognition."""

import argparse
import csv
from functools import cache
from pathlib import Path
import sys

import optical_trial

GATE = Path(__file__).resolve().parents[1] / 'micropython/ur_assembly_gate.py'


@cache
def deck(fragment, mixed):
    # Load bench dependencies before the firmware compatibility modules.
    import bench_fixtures as fx
    from urtypes.crypto import PSBT

    if fragment not in (30, 80, 120, 200):
        raise ValueError('Unknown public fragment size')
    texts = fx.payloads('ur-psbt', fragment, mixed=mixed)
    expected = PSBT(fx.scans.fixture_psbt()).to_cbor()
    from seedsigner_port.ur2.bytewords import Bytewords, Bytewords_Style_minimal
    from seedsigner_port.ur2.fountain_encoder import Part
    from seedsigner_port.ur2.fountain_utils import choose_fragments

    equations = []
    for text in texts:
        body = Bytewords.decode(Bytewords_Style_minimal, text.split('/')[-1].lower())
        part = Part.from_cbor(body)
        indexes = set(choose_fragments(part.seq_num, part.seq_len, part.checksum))
        if mixed and len(indexes) != 3:
            raise ValueError('Public three-way fixture changed')
        equations.append(indexes)
    if mixed and rank(equations, range(1, len(texts) + 1), part.seq_len) != (12, 12):
        raise ValueError('Public three-way deck lost independence')
    return texts, expected, equations, part.seq_len


def rank(equations, sequence, count):
    """Independent upper bound. Reduce index sets only, largest index first."""
    basis = {}
    for attempt, position in enumerate(sequence, 1):
        if not position:
            continue
        row = set(equations[position - 1])
        while row:
            key = max(row)
            if key not in basis:
                basis[key] = row
                break
            row ^= basis[key]
        if len(basis) == count:
            return attempt, count
    return 0, len(basis)


def replay(receiver, texts, sequence, expected):
    decoder = receiver()
    previous = 0
    for attempt, position in enumerate(sequence, 1):
        # The live DecodeQR.add_image also suppresses repeats across misses.
        if not position or position == previous:
            continue
        previous = position
        if not decoder.receive_part(texts[position - 1]):
            raise ValueError('Public UR rejected')
        if decoder.is_complete():
            if not decoder.is_success() or bytes(decoder.result_message().cbor) != expected:
                raise ValueError('Public UR bytes differ')
            return attempt
    return 0


def motion_cases(index, row):
    """Reader-only runs continue after a complete message. They have no live_done."""
    key = (30, False)
    texts, _, equations, count = deck(*key)
    paired = 'base_trace' in row
    if (
        row.get('case', 'ur-psbt') != 'ur-psbt'
        or int(row.get('fragment', 30)) != 30
        or int(row.get('symbols', len(texts))) != len(texts)
        or int(row['skipped_slots'])
    ):
        raise ValueError(f'Invalid motion deck or skipped slots on row {index}')
    if paired:
        a, b = row['base_trace'], row['lead_trace']
        both = sum(x != '.' and y != '.' for x, y in zip(a, b))
        if (
            any(x != y and '.' not in (x, y) for x, y in zip(a, b))
            or both != int(row['both'])
            or any(int(row[p + 'hits']) != both + int(row[p + 'only']) for p in ('base_', 'lead_'))
        ):
            raise ValueError(f'Inconsistent paired reads on row {index}')
    for offset, prefix in enumerate(('base_', 'lead_') if paired else ('',)):
        trace = row[prefix + 'trace' if paired else 'symbol_trace']
        seq = optical_trial.trace_indexes(trace, len(texts))
        done = row.get(prefix + 'replay_done')
        if (
            len(seq) != int(row['attempts'])
            or len(seq) - seq.count(0) != int(row[prefix + 'hits'])
            or len(set(seq) - {0}) != int(row[prefix + 'distinct'])
            or (done is not None and int(done) != rank(equations, seq, count)[0])
        ):
            raise ValueError(f'Inconsistent motion trace on row {index}')
        yield (2 * index - 1 + offset if paired else index), key, trace, None


def cases(rows):
    for index, row in enumerate(rows, 1):
        if 'base_trace' in row or ('position_hz' in row and 'outcome' not in row):
            yield from motion_cases(index, row)
            continue
        if row['case'] != 'ur-psbt':
            continue
        key = int(row['fragment']), row.get('profile') == 'mixed'
        texts = deck(*key)[0]
        trace = row['symbol_trace']
        seq = optical_trial.trace_indexes(trace, len(texts))
        if (
            len(texts) != int(row['symbols'])
            or len(seq) != int(row['attempts'])
            or len(seq) - seq.count(0) != int(row['hits'])
            or sum(1 << (x - 1) for x in set(seq) if x) != int(row['seen_mask'])
            or row['outcome'] not in ('verified', 'partial', 'no_matches')
        ):
            raise ValueError(f'Inconsistent scan counters on row {index}')
        yield index, key, trace, len(seq) if row['outcome'] == 'verified' else 0


def rotations():
    symbols = 'BCMNOPQRSTUVWX'
    for pos in range(len(symbols)):
        yield pos + 1, (30, False), symbols[pos:] + symbols[:pos], None
    yield 15, (30, False), symbols[::-1], None
    yield 16, (30, False), 'BDFHJLNPRTVX' * 4, None


def report(inputs, stream, gate=None):
    groups = {}
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(
        (
            'row',
            'attempts',
            'required',
            'rank',
            'live_done',
            'reference_host_done',
            'earliest',
            'scanner_host_done',
        )
    )
    for index, key, trace, actual in inputs:
        texts, expected, equations, count = deck(*key)
        from seedsigner_port.decode_platform import dependency
        from seedsigner_port.ur2.ur_decoder import URDecoder as Reference

        scanner = dependency('seedsigner.helpers.ur2.ur_decoder', 'URDecoder')
        seq = optical_trial.trace_indexes(trace, len(texts))
        first, independent = rank(equations, seq, count)
        original = replay(Reference, texts, seq, expected)
        current = replay(scanner, texts, seq, expected)
        if first != current or any(
            done and (not first or done < first) for done in (original, actual)
        ):
            raise ValueError(f'Unexpected first completion on row {index}')
        writer.writerow((index, len(seq), count, independent, actual, original, first, current))
        if gate:
            groups.setdefault(key, []).append((index, trace, first, independent))
    if gate:
        if not groups or sum(len(t) for cases in groups.values() for _, t, _, _ in cases) > 16384:
            raise ValueError('Board replay requires 1 to 16384 total attempts')
        # Only generated public decks, checked symbols and host-derived
        # integers enter the script. Never interpolate raw CSV fields.
        generated = []
        for key, samples in groups.items():
            texts, expected, _, count = deck(*key)
            generated.append((texts, optical_trial.digest(expected), count, samples))
        with gate.open('x') as out:
            out.write(f'ALPHABET={optical_trial.SYMBOLS!r}\nDECKS={generated!r}\n')
            out.write(GATE.read_text())


def check_orders(texts, expected, equations, count, sequence, scanner):
    """Try every starting frame in both directions, preserving misses and duplicates."""
    _, original_rank = rank(equations, sequence, count)
    positions = []
    for direction in (sequence, sequence[::-1]):
        for start in range(len(sequence)):
            rotated = direction[start:] + direction[:start]
            first, independent = rank(equations, rotated, count)
            done = replay(scanner, texts, rotated, expected)
            if independent != original_rank or first != done:
                raise ValueError('Receiver disagrees with independent replay')
            positions.append(done)
    return (
        original_rank,
        len(positions),
        sum(bool(p) for p in positions),
        min(positions),
        max(positions),
    )


def order_report(inputs, stream):
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(('row', 'attempts', 'required', 'rank', 'orders', 'completed', 'first', 'last'))
    for index, key, trace, _ in inputs:
        texts, expected, equations, count = deck(*key)
        from seedsigner_port.decode_platform import dependency

        scanner = dependency('seedsigner.helpers.ur2.ur_decoder', 'URDecoder')
        sequence = optical_trial.trace_indexes(trace, len(texts))
        result = check_orders(texts, expected, equations, count, sequence, scanner)
        writer.writerow((index, len(sequence), count, *result))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--csv', type=Path, help='Ordered public camera sweep')
    source.add_argument(
        '--rotations', action='store_true', help='Rotations, reverse and alternate reads'
    )
    parser.add_argument(
        '--gate', type=Path, help='Create a public USB replay script, without running it'
    )
    parser.add_argument(
        '--check-orders',
        action='store_true',
        help='Check every cyclic start in both directions for each CSV trace on the host',
    )
    args = parser.parse_args()
    if args.check_orders and (not args.csv or args.gate):
        parser.error('--check-orders requires --csv and runs on the host only')
    if args.csv:
        with args.csv.open(newline='') as src:
            inputs = cases(csv.DictReader(src))
            if args.check_orders:
                order_report(inputs, sys.stdout)
            else:
                report(inputs, sys.stdout, args.gate)
    else:
        report(rotations(), sys.stdout, args.gate)


if __name__ == '__main__':
    main()
