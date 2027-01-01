# SPDX-License-Identifier: MIT
"""Measure a QR entering view with the sensor clock and public symbols only."""

from pathlib import Path

import camera_light
import optical_trial

COUNT = 240
WINDOW_MS = 500


def prepare(request, frames):
    """Use a white panel for the first 12 slots of the 24-symbol deck."""
    hashes = request['hashes']
    optical_trial.validate(request['case'], hashes, request['budget_ms'])
    if (
        request['case'] != 'ur-psbt'
        or request['fragment'] != 30
        or request['gray'] != 255
        or request['fps'] != 10
        or len(frames) != len(hashes)
        or len(frames) != 24
    ):
        raise ValueError('Arrival requires the bright 24-symbol public deck at 10 Hz')
    blank = bytes([255]) * len(frames[0])
    gate = Path(__file__).resolve().parents[1] / 'micropython/camera_light_gate.py'
    code = (
        'import machine\nassert machine.last_reset() is None\n'
        f'TARGET=0\nSEED=122\nCOUNT={COUNT}\nDECODE=True\nMETER=True\nEXPECTED={hashes!r}\n'
        + gate.read_text()
    )
    return code, [blank] * 12 + frames[12:]


def read_result(serial):
    data = camera_light.summarize(serial)
    if data['frames'] != COUNT or not data['readers']:
        raise ValueError('Incomplete arrival probe')
    return data['rows']


def delays(rows):
    """Estimate first-decode to first-match time from central p05 and p95."""
    visible = [row[6] * 5 < row[8] * 3 for row in rows]
    for i in range(6, len(rows) - 7):
        # Suppress isolated dark samples and transitions during startup.
        # Keep failed arrivals. Drop the right-censored window at shutdown.
        if not visible[i] or any(visible[i - 6 : i]) or sum(visible[i : i + 8]) < 4:
            continue
        start = rows[i][0] - rows[i][2]
        if rows[-1][0] - start < WINDOW_MS:
            break
        yield next((r[0] - start for r in rows[i:] if r[0] - start <= WINDOW_MS and r[5]), None)


def report(rows):
    if (
        len(rows) != COUNT
        or any(
            len(row) != 9
            or any(type(x) is not int or x < 0 for x in row)
            or (row[5] != 0 and not 13 <= row[5] <= 24)
            or row[2] > row[0]
            or not row[6] <= row[8] <= 255
            for row in rows
        )
        or any(a[0] >= b[0] for a, b in zip(rows, rows[1:]))
    ):
        raise ValueError('Invalid arrival data')
    times = list(delays(rows))
    if not times:
        raise ValueError('No measurable appearance. Check lighting and alignment')
    hits = [t for t in times if t is not None]
    return dict(
        frames=len(rows),
        arrivals=len(times),
        acquired=len(hits),
        max_ms=max(hits, default=None),
        delays_ms=' '.join('miss' if t is None else str(t) for t in times),
    )
