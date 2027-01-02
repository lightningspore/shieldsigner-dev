# SPDX-License-Identifier: MIT
"""Bound a Full Pico ScanView trial and validate the public deck and final route."""

import ast
import hashlib
import re
from pathlib import Path

CASES = {
    'address': ('AddressVerificationStartView', 'bitcoin_address', 'address_sha256'),
    'seedqr': ('SeedFinalizeView', 'seed__seedqr', 'seed_sha256'),
    'ur-psbt': ('PSBTSelectSeedView', 'psbt__ur2', 'psbt_sha256'),
}
GATE = Path(__file__).resolve().parents[1] / 'micropython/optical_scan_gate.py'
SYMBOLS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdef'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def validate(case, hashes, budget_ms):
    if (
        case not in CASES
        or type(budget_ms) is not int
        or not 500 <= budget_ms <= 60000
        or not 1 <= len(hashes) <= 32
        or len(set(hashes)) != len(hashes)
        or any(not re.fullmatch('[0-9a-f]{64}', value) for value in hashes)
        or (case != 'ur-psbt' and len(hashes) != 1)
    ):
        raise ValueError('Invalid public scan configuration')


def validate_target(value):
    if type(value) is not int or not (value == 0 or 8 <= value <= 200):
        raise ValueError('Expected calibration (0) or an AE setpoint from 8 to 200')


def script(case, hashes, budget_ms, *, ae_target=None, timing_enabled=None):
    validate(case, hashes, budget_ms)
    config = f'CASE={case!r}\nSCAN_CHECK=({budget_ms}, {hashes!r})\n'
    if ae_target is not None:
        validate_target(ae_target)
        config += f'OPTICAL_AE_TARGET={ae_target}\n'
    if timing_enabled is not None:
        if type(timing_enabled) is not bool or case != 'ur-psbt':
            raise ValueError('Timing comparisons require an animated public PSBT')
        config += f'OPTICAL_TIMING={timing_enabled}\n'
    return config + GATE.read_text()


def read_result(serial):
    """Strip REPL echoes and require a clean completion and drained display."""
    lines = serial.splitlines()

    def one(tag):
        rows = [line[len(tag) :] for line in lines if line.startswith(tag)]
        if len(rows) != 1:
            raise ValueError('Missing or duplicate ' + tag)
        return rows[0]

    if (
        'Traceback (most recent call last)' in serial
        or not re.fullmatch('[0-9a-f]{24}', one('@@CONSOLE_DONE '))
        or one('@@OPTICAL_RESET_BEFORE ') != 'None'
    ):
        raise ValueError('USB trial failed or device reset')
    info = ast.literal_eval(one('@@SCAN_RESULT '))
    before, after = map(int, one('@@SCAN_DMA before/after ').split())
    if not isinstance(info, dict) or before < 0 or after - before != info.get('paints'):
        raise ValueError('LCD transfer count mismatch')
    return info


def trace_indexes(trace, symbols):
    """One-based public deck positions, with a zero for each missed frame."""
    if (
        not isinstance(trace, str)
        or not 1 <= len(trace) <= 4096
        or not 1 <= symbols <= len(SYMBOLS)
        or not set(trace) <= set('.' + SYMBOLS[:symbols])
    ):
        raise ValueError('Invalid public symbol trace')
    return [SYMBOLS.find(char) + 1 for char in trace]


def verify_timing(info, enabled):
    """Check the control decision at the request, before gain can change again."""
    keys = ('timing_frame', 'timing_ms', 'timing_gain')
    if (
        type(enabled) is not bool
        or info.get('timing_enabled') is not enabled
        or any(type(info.get(k)) is not int for k in keys)
    ):
        raise ValueError('Bench did not confirm the requested scan timing')
    frame, ms, gain = (info[k] for k in keys)
    if frame or ms or gain:
        if not (
            enabled
            and 0 < frame < info['attempts']
            and 2000 <= ms <= info['ms']
            and 128 <= gain <= 99614
            and info['symbol_trace'][:frame].strip('.')
        ):
            raise ValueError('Invalid scan timing request')
    if info.get('frame_lines') != (1408 if 24 * 128 <= gain < 48 * 128 else 1360):
        raise ValueError('Unexpected scan timing readback')
    return {k: info[k] for k in keys}


def verify(info, case, symbols, budget_ms, expected_digest):
    """Return only counts and timings. Expiry is distinct from a USB or assertion failure."""
    view, qr_type, key = CASES[case]
    fields = ('ms', 'attempts', 'paints', 'span_ms', 'hits', 'first_hit_ms', 'seen', 'progress')
    if (
        info.get('case') != case
        or any(type(info.get(k)) is not int or info[k] < 0 for k in fields)
        or type(info.get('expired')) is not bool
        or info.get('complete') is not (not info['expired'])
    ):
        raise ValueError('Invalid optical trial result')
    ms, frames, paints, span, hits, first, mask, progress = (info[k] for k in fields)
    distinct = mask.bit_count()
    if (
        not ms
        or not frames
        or not 1 <= symbols <= 32
        or mask >= 1 << symbols
        or not distinct <= hits <= frames
        or bool(hits) != bool(mask)
        or bool(hits) != bool(first)
        or first > ms
        or span > ms
        or (frames > 1) != bool(span)
        or paints > frames
        or progress > 100
    ):
        raise ValueError('Inconsistent optical counters')
    trace = info.get('symbol_trace')
    indexes = trace_indexes(trace, symbols)
    if (
        len(indexes) != frames
        or frames - indexes.count(0) != hits
        or sum(1 << (i - 1) for i in set(indexes) if i) != mask
        or (info['complete'] and not indexes[-1])
    ):
        raise ValueError('Inconsistent public symbol trace')
    if info['expired']:
        if (
            ms < budget_ms
            or info.get('view') is not None
            or progress == 100
            or (not hits and progress)
            or (hits and info.get('qr_type') != qr_type)
        ):
            raise ValueError('Invalid frame-boundary timeout')
        outcome = 'partial' if hits else 'no_matches'
    else:
        if (
            progress != 100
            or not hits
            or info.get('view') != view
            or info.get('qr_type') != qr_type
            or info.get(key) != expected_digest
            or (case == 'seedqr' and info.get('words') != 12)
            or (case == 'ur-psbt' and (info.get('inputs'), info.get('outputs')) != (1, 2))
        ):
            raise ValueError('Unexpected public result or application route')
        outcome = 'verified'
    if any(
        type(info.get(k)) is not int or not low <= info[k] <= high
        for k, low, high in (
            ('exposure_lines', 1, 1352),
            ('gain_code', 128, 99614),
            ('ae_mean_q8', 0, 255 * 256),
        )
    ):
        raise ValueError('Invalid exposure snapshot')
    # Previous RAM images did not report VTS. Never infer a readback.
    total = info.get('frame_lines')
    if total is not None and (
        type(total) is not int
        or total not in (1360, 1408)
        or (total == 1408 and (case != 'ur-psbt' or not hits or ms < 2000))
    ):
        raise ValueError('Invalid scan frame length')
    return dict(
        outcome=outcome,
        app_ms=ms,
        first_hit_ms=first or None,
        attempts=frames,
        hits=hits,
        distinct=distinct,
        seen_mask=mask,
        progress=progress,
        lcd_paints=paints,
        span_ms=span,
        attempts_s=round(1000 * (frames - 1) / span, 2) if span else None,
        exposure_lines=info['exposure_lines'],
        gain_code=info['gain_code'],
        ae_mean_q8=info['ae_mean_q8'],
        frame_lines=total,
        symbol_trace=trace,
    )
