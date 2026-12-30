# SPDX-License-Identifier: MIT
# Public optical fixtures only. Timings exclude console output.
import camera, display, gc, qr, time, ui

ui.init()
ui.overlays(0, 0)
ui.overlays(5)
ui.overlays(2)
camera.init()
print('@@PANEL', display.WIDTH, display.status()['spi_divisor'])
for mode in ('camera', 'decode', 'preview', 'both'):
    gc.collect()
    show = mode in ('preview', 'both')
    decode = mode in ('decode', 'both')
    samples = []
    if show:
        ui.scan_begin('Scan benchmark')
    try:
        start = time.ticks_ms()
        camera.start_preview()
        ready = time.ticks_ms()
        for i in range(13):
            a = time.ticks_ms()
            frame = camera.next_preview()
            b = time.ticks_ms()
            hit = qr.decode_preview(frame[:307200], 640, 480) if decode else None
            c = time.ticks_ms()
            if show:
                ui.scan_frame(frame)
                ui.scan_status(25, 1 if hit else 3, True)
            d = time.ticks_ms()
            samples.append((b - a, c - b, d - c, int(hit is not None)))
    finally:
        camera.stop_preview()
        if show:
            ui.scan_end()
            assert not ui.scan_state()['active']
    totals = [sum(row[j] for row in samples[1:]) for j in range(4)]
    print('@@TIMING', mode, 'start', ready - start, 'first', samples[0], '12x_ms_hits', totals)
print('@@PASS scan-timing')
