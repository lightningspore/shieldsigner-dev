# SPDX-License-Identifier: MIT
"""Generate a public USB gate or compare its completed transcript to host LVGL."""

import argparse
import inspect
import os
import json
from pathlib import Path
import re

from desktop import OUT, TARGET, sample_frame, Native, exercise, scenarios, screen


ROOT = Path(__file__).resolve().parents[1]


def script(optical=False):
    cases = []
    for name, page, keys, index in scenarios():
        builder, cfg = screen(page)
        cases.append((name, builder, json.dumps(cfg), keys, index))
    startup = (ROOT / 'micropython/app_boot_flow_gate.py').read_text()
    wake = (ROOT / 'micropython/ui_wake_gate.py').read_text()
    camera = (ROOT / 'micropython/landscape_optical.py').read_text() if optical else ''
    return (
        startup
        + '\n'
        + wake
        + '\n'
        + camera
        + '\n'
        + (
            """import ui, display, hashlib, gc
assert display.WIDTH == 320
ui.init()
def run_ui_cases(cases):
    for name, builder, config, keys, index in cases:
        gc.collect()
        ui.render(builder, config)
        for key in keys:
            ui.key(key, True)
            ui.key(key, False)
            assert ui.event() is None
        frame = ui.framebuffer()
        assert len(frame) == 153600
        digest = hashlib.sha256(frame).hexdigest()
        ui.key(10, True)
        ui.key(10, False)
        event = ui.event()
        assert event and event[0] == 1 and event[1] == index
        print('@@LANDSCAPE', name, digest)
    ui.scan_begin('Scan QR')
    try:
        ui.scan_frame(sample_frame(%r))
        ui.scan_status(37, 1, True)
        print('@@LANDSCAPE preview', hashlib.sha256(ui.framebuffer()).hexdigest())
    finally:
        ui.scan_end()
    ui.render(cases[0][1], cases[0][2])
%s
run_ui_cases(%r)
print('@@LANDSCAPE_END')
"""
            % (TARGET, inspect.getsource(sample_frame), cases)
        )
    )


def compare(expected, output):
    output = output.replace('\r\n', '\n')
    rows = re.findall(r'^@@LANDSCAPE ([a-z-]+) ([0-9a-f]{64})$', output, re.M)
    if (
        re.findall(r'^@@BOOT_HOME ([a-f0-9]{64})$', output, re.M) != [expected['home-scan']]
        or not re.search(
            r'^@@PASS original-boot-entry-splash-development-warning-home [0-9]+$', output, re.M
        )
        or output.splitlines().count('@@PASS ui-wake-home') != 1
        or list(expected) != [name for name, _ in rows]
        or not re.search(r'^@@LANDSCAPE_END\n@@CONSOLE_DONE [a-f0-9]{24}$', output, re.M)
        or 'Traceback' in output.split('paste mode')[-1]
    ):
        raise ValueError('Incomplete, out-of-order or failed USB run')
    return {
        name: dict(desktop=expected[name], pico=value, match=value == expected[name])
        for name, value in rows
    }


def bench(optical):
    return run_console(script(optical))


def run_console(source):
    # Use the same checked-in console transport locally and on the lab host.
    import subprocess
    import sys

    host = os.environ.get('SS_BENCH_SSH')
    if host:
        command = [
            'ssh',
            '-o',
            'BatchMode=yes',
            '--',
            host,
            """set -eu
cd /run/ss-pico/check
test "$(cat /sys/bus/usb/devices/1-1/serial)" = ss-pico-lcd
uid=$(stat -c %u baremetal/logs)
test "$uid" -gt 0
exec setpriv --reuid "$uid" --regid dialout --clear-groups --no-new-privs sh -ec '
gate=$(mktemp baremetal/logs/landscape.XXXXXXXX)
trap "rm -f $gate" EXIT
cat > "$gate"
PYTHONPATH=. python3 baremetal/tools/usb_console.py --serial ss-pico-lcd "$gate"
'""",
        ]
    else:
        command = [
            sys.executable,
            str(ROOT / 'tools/usb_console.py'),
            '--serial',
            'ss-pico-lcd',
            '/dev/stdin',
        ]
    run = subprocess.run(command, input=source, text=True, stdout=subprocess.PIPE, timeout=90)
    if run.returncode:
        raise RuntimeError(
            'USB run failed. Inspect the bench console evidence in baremetal/logs/phase-11.'
        )
    return run.stdout


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path, nargs='?')
    parser.add_argument('--bench', action='store_true')
    args = parser.parse_args()
    if args.log is None and not args.bench:
        print(script(), end='')
    else:
        (OUT / 'comparison.json').unlink(missing_ok=True)
        expected = exercise(Native())
        optical = os.environ.get('SS_PUBLIC_SEEDQR') == '1'
        output = bench(optical) if args.bench else args.log.read_text()
        result = compare(expected, output)
        if optical:
            (elapsed,) = re.findall(r'^@@PUBLIC_SEEDQR_MS ([0-9]+)$', output, re.M)
            print('PASS optical 24-word SeedQR', elapsed, 'ms')
        print('PASS startup and screensaver recovery')
        (OUT / 'comparison.json').write_text(json.dumps(result, indent=2) + '\n')
        for case, row in result.items():
            print('PASS' if row['match'] else 'DIFF', case)
        if not all(row['match'] for row in result.values()):
            raise SystemExit(1)
