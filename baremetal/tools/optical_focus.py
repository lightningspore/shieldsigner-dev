# SPDX-License-Identifier: MIT
"""Check when RAWAF detail coincides with reads of the public 24-symbol deck."""

import csv
import gzip
import sys
from collections import Counter
from contextlib import contextmanager
from itertools import islice
from pathlib import Path
from statistics import median

import optical_replay
import optical_trial

EVIDENCE = Path(__file__).resolve().parents[1] / 'evidence'
PLANES = ('v1', 'v2', 'h1', 'h2')
# Use the same 92 attempts for every offset, with two neighbors on either side.
MIDDLE = range(2, 94)


def frames(row, samples, number):
    trace = optical_trial.trace_indexes(row['symbol_trace'], 24)
    block = list(islice(samples, 96))
    if (
        int(row['run']) != number
        or row['case'] != 'ur-psbt'
        or int(row['fragment']) != 30
        or int(row['symbols']) != 24
        or int(row['skipped_slots'])
        or int(row['attempts']) != 96
        or len(block) != 96
        or len(trace) != 96
        or 96 - trace.count(0) != int(row['hits'])
        or len(set(trace) - {0}) != int(row['distinct'])
        or any(len(r) != 7 or r[:3] != [number, i + 1, trace[i]] for i, r in enumerate(block))
    ):
        raise ValueError(f'Invalid frame association in trial {number}')
    planes = {}
    for col, name in enumerate(PLANES, 3):
        values = [r[col] for r in block]
        if (
            min(values) < 0
            or max(values) >= 1 << 30
            or median(values[48:]) != float(row['focus_' + name])
        ):
            raise ValueError(f'Invalid {name} statistics in trial {number}')
        planes[name] = values
    return trace, planes


def separation(scores, trace, offset):
    """Probability a hit outscores a miss in one trial. Split ties evenly."""
    hits = [scores[i + offset] for i in MIDDLE if trace[i]]
    misses = [scores[i + offset] for i in MIDDLE if not trace[i]]
    if not hits or not misses:
        raise ValueError('Both hits and misses are required')
    wins = sum((a > b) + 0.5 * (a == b) for a in hits for b in misses)
    return wins / (len(hits) * len(misses))


def mask(scores, trace, offset):
    # Retrospective quartiles require the whole trial. Keep every time slot.
    result = trace.copy()
    for i in sorted(MIDDLE, key=lambda i: scores[i + offset])[: len(MIDDLE) // 4]:
        result[i] = 0
    return result


def completion(trace):
    texts, expected, equations, count = optical_replay.deck(30, False)
    from seedsigner_port.decode_platform import dependency

    scanner = dependency('seedsigner.helpers.ur2.ur_decoder', 'URDecoder')
    attempt, rank = optical_replay.rank(equations, trace, count)
    if optical_replay.replay(scanner, texts, trace, expected) != attempt:
        raise ValueError('Scanner and independent completion disagree')
    return attempt, rank


def compare(rows, samples):
    groups = {}
    for i, row in enumerate(rows, 1):
        trace, planes = frames(row, samples, i)
        original, rank = completion(trace)
        if (original, rank) != (int(row['replay_done']), int(row['replay_rank'])):
            raise ValueError(f'Original replay changed in trial {i}')
        for offset in range(-2, 3):
            key = (row['request_lines'], row['period_ticks'], offset)
            stats = groups.setdefault(key, Counter())
            for name, scores in planes.items():
                stats[name] += separation(scores, trace, offset)
            reduced = mask(planes['v1'], trace, offset)
            done, _ = completion(reduced)
            if done and (not original or done < original):
                raise ValueError('Dropping reads cannot improve the first possible completion')
            stats.update(
                trials=1,
                checked_hits=sum(bool(trace[j]) for j in MIDDLE),
                masked=len(MIDDLE) // 4,
                lost_hits=reduced.count(0) - trace.count(0),
                lost_symbols=len(set(trace) - set(reduced)),
                original=bool(original),
                complete=bool(done),
                later=bool(done and done > original),
            )
    if not groups or next(samples, None) is not None:
        raise ValueError('Missing trials or unclaimed frames')
    for (lines, period, offset), stats in groups.items():
        for name in PLANES:
            stats[name] = round(stats[name] / stats['trials'], 4)
        yield dict(lines=lines, period=period, offset=offset, **stats)


@contextmanager
def evidence():
    path = EVIDENCE / 'camera-isp-focus.csv.gz'
    with (EVIDENCE / 'camera-isp-sharp.csv').open() as scans, gzip.open(path, 'rt') as source:
        reader = csv.reader(source)
        if next(reader, None) != ['run', 'frame', 'symbol', *PLANES]:
            raise ValueError('Unexpected focus table')
        yield csv.DictReader(scans), (list(map(int, r)) for r in reader)


def main():
    with evidence() as (scans, samples):
        rows = list(compare(scans, samples))
    writer = csv.DictWriter(sys.stdout, rows[0].keys(), lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)


if __name__ == '__main__':
    main()
