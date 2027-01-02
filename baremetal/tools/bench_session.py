# SPDX-License-Identifier: MIT
"""Run one public optical trial on an already reserved 1024x600 Linux bench VT."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import fcntl
from importlib.util import find_spec
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

import bench_fb
import optical_arrival
import optical_map
import optical_trial
import optical_tracking

TTY = Path('/sys/class/tty/tty0/active')
SIZE = 1024 * 600 * 4


def prepare(request):
    """Require exact geometry and construct the USB program from our own checkout."""
    grids = request['grids']
    scale, x, y, fps, gray, settle = (
        request[k] for k in ('scale', 'x', 'y', 'fps', 'gray', 'settle_ms')
    )
    if (
        not 1 <= len(grids) <= 32
        or any(type(n) is not int for n in (scale, x, y, fps, gray, settle))
        or not 1 <= scale <= 16
        or not 1 <= fps <= 20
        or not 0 <= gray <= 255
        or not 0 <= settle <= 1000
        or len(grids) != len(request['hashes'])
        or len(set(grids)) != len(grids)
    ):
        raise ValueError('Invalid display settings or public deck')
    width = len(grids[0].splitlines())
    if width * scale > 600 or any(len(grid.splitlines()) != width for grid in grids):
        raise ValueError('Inconsistent geometry or scale would be clamped')
    if request.get('probe') in optical_tracking.READER_PROBES:
        return optical_tracking.prepare(request)
    frames = bench_fb.sequence('\n\n'.join(grids), scale, x, light=gray, offset_y=y)
    if len(frames) != len(grids):
        raise ValueError('Invalid grid separator')
    if request.get('probe') == 'arrival':
        return optical_arrival.prepare(request, frames)
    if request.get('probe') == 'panel-app':
        return optical_tracking.panel_application(request, frames)
    if request.get('probe') == 'phase':
        frames = optical_tracking.PhaseFrames(request, frames)
    elif 'probe' in request:
        raise ValueError('Unknown optical probe')
    code = optical_trial.script(
        request['case'],
        request['hashes'],
        request['budget_ms'],
        ae_target=request.get('ae_target'),
        timing_enabled=request.get('timing_enabled'),
    )
    return code, frames


def active():
    return TTY.read_text().strip() == 'tty8'


def write_frame(fd, frame):
    if not active():
        raise RuntimeError('Bench VT is no longer active')
    if os.pwrite(fd, frame, 0) != SIZE or os.pread(fd, SIZE, 0) != frame:
        raise RuntimeError('Framebuffer write or readback failed')


@contextmanager
def display():
    if not active() or [
        (bench_fb.FB / k).read_text().strip() for k in ('virtual_size', 'bits_per_pixel', 'stride')
    ] != ['1024,600', '32', '4096']:
        raise RuntimeError('Reserve tty8 with the packed 1024x600 display before running')
    with open('/dev/fb0', 'r+b', buffering=0) as fb:
        fd = fb.fileno()
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        original = os.pread(fd, SIZE, 0)
        if len(original) != SIZE:
            raise RuntimeError('Could not save the bench panel')
        try:
            yield lambda frame: write_frame(fd, frame)
        finally:
            # Never draw over another VT if the operator has switched away.
            if active():
                write_frame(fd, original)


def usb(serial, code, budget, parse):
    timeout = budget // 1000 + 8
    result = subprocess.run(
        [
            sys.executable,
            str(Path(__file__).with_name('usb_console.py')),
            '--serial',
            serial,
            '--timeout',
            str(timeout),
            '/dev/stdin',
        ],
        input=code,
        text=True,
        capture_output=True,
        timeout=timeout + 10,
    )
    if result.returncode:
        raise RuntimeError('USB console failed. Check the local console log.')
    return parse(result.stdout)


def play(show, frames, fps, settle_ms, scan):
    """Advance against a source clock. Report every skipped slot, including setup."""
    show(frames[0])
    start = time.monotonic()
    last = skipped = 0
    with ThreadPoolExecutor(max_workers=1) as worker:
        future = None
        while True:
            elapsed = time.monotonic() - start
            slot = int(elapsed * fps) if len(frames) > 1 else 0
            if slot > last:
                show(frames[slot % len(frames)])
                skipped += slot - last - 1
                last = slot
            if future is None and elapsed * 1000 >= settle_ms:
                future = worker.submit(scan)
            if future is not None and future.done():
                return dict(result=future.result(), writes=last + 1 - skipped, skipped=skipped)
            time.sleep(0.002)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serial', required=True, help='Exact development USB identity')
    args = parser.parse_args()
    if not args.serial.strip():
        parser.error('Specify the board serial')
    if find_spec('serial') is None:
        parser.error('Install pyserial on the monitor host first')
    request = json.loads(sys.stdin.buffer.read(2_000_000))
    if 'pattern' in request:
        code, frames = optical_map.prepare(request)
        fps, delay, budget, parse = 1, 300, 15000, optical_map.read_result
    else:
        code, frames = prepare(request)
        fps, delay = request['fps'], request['settle_ms']
        if request.get('probe') in ('motion', 'phase', 'panel-app', *optical_tracking.METER_PROBES):
            fps = request['position_hz']
        budget = request['budget_ms']
        parse = {
            'arrival': optical_arrival.read_result,
            **dict.fromkeys(optical_tracking.READER_PROBES, optical_tracking.read_result),
        }.get(request.get('probe'), optical_trial.read_result)

    def stop(*_):
        raise SystemExit(1)

    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, stop)
    with display() as show:
        reply = play(
            show,
            frames,
            fps,
            delay,
            lambda: usb(args.serial, code, budget, parse),
        )
        if not active():
            raise RuntimeError('Bench VT switched during scan')
    print(json.dumps(reply))


if __name__ == '__main__':
    main()
