# SPDX-License-Identifier: MIT
"""Compare matched synchronous and DMA UR PSBT optical gate transcripts."""

import argparse
from dataclasses import dataclass
from pathlib import Path
import re
from statistics import median


@dataclass(frozen=True)
class Run:
    sync: bool
    intervals: int
    paints: int
    span_ms: int
    total_ms: int


def one(pattern, text):
    matches = re.findall(pattern, text, re.M)
    if len(matches) != 1:
        raise ValueError('Expected one match for ' + pattern)
    return matches[0]


def parse(text, verify):
    # Exclude any traceback from interrupting the interactive app before paste.
    token = one(r"^print\('@@CONSOLE_DONE ([0-9a-f]+)'\)\r?$", text)
    script, output = text.split(f"print('@@CONSOLE_DONE {token}')", 1)
    sync = one(r'^FORCE_SYNC=(True|False)\r?$', script) == 'True'
    if one(r'^@@CONSOLE_DONE ([0-9a-f]+)\r?$', output) != token:
        raise ValueError('Mismatched console token')
    result = verify('ur-psbt', output)
    frames, paints, span = map(
        int, one(r'^@@SCAN_RATE frames/paints/span_ms/fps (\d+) (\d+) (\d+) ', output)
    )
    before, after = map(int, one(r'^@@SCAN_DMA before/after (\d+) (\d+)\r?$', output))
    if frames < 2 or not 0 < paints <= frames or not 0 < span <= result['ms']:
        raise ValueError('Invalid scan counters')
    if after - before != (0 if sync else paints):
        raise ValueError('Unexpected DMA completion count')
    return Run(sync, frames - 1, paints, span, result['ms'])


def summarize(runs):
    if not runs or len(runs) % 2 or any(a.sync == b.sync for a, b in zip(runs[::2], runs[1::2])):
        raise ValueError('Supply successive sync/DMA pairs in capture order')
    for sync in (True, False):
        group = [r for r in runs if r.sync == sync]
        seconds = sum(r.span_ms for r in group) / 1000
        totals = [r.total_ms for r in group]
        attempts = sum(r.intervals for r in group)
        paints = sum(r.paints for r in group)
        reached = sum(1000 * r.intervals >= 20 * r.span_ms for r in group)
        print(
            'Sync' if sync else 'DMA',
            f'{len(group)} scans, {attempts} intervals in {seconds:.3f}s, '
            f'{attempts / seconds:.2f} attempts/s ({reached} at least 20), '
            f'{paints} paints ({paints / seconds:.2f}/s), '
            f'median {median(totals)} ms ({min(totals)}–{max(totals)})',
        )


if __name__ == '__main__':
    from bench_fixtures import verify

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        'logs',
        type=Path,
        nargs='+',
        help='usb_console.py stdout in capture order at one source FPS',
    )
    args = parser.parse_args()
    summarize([parse(path.read_bytes().decode('latin-1'), verify) for path in args.logs])
