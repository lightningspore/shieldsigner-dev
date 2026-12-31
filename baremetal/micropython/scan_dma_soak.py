# SPDX-License-Identifier: MIT
# Public animated target only. Exercise preview DMA and camera decoding together.
# Prepend SPI_LIMIT=15000000 for the faster clock. No PSBT assembly here.
import camera, display, gc, qr, time, ui

ui.init()
ui.overlays(0, 0)
ui.overlays(2)
ui.overlays(5)
camera.init()
gc.collect()
before = ui.scan_dma()
assert not before['busy'] and not before['error']
limit = globals().pop('SPI_LIMIT', 10000000)
hz = display.spi_limit(limit)
try:
    ui.scan_begin('SPI preview')
    try:
        camera.start_preview()
        try:
            hits = paints = 0
            start = time.ticks_ms()
            for i in range(900):
                frame = camera.next_preview()
                hit = qr.decode_preview(frame[:307200], 640, 480) is not None
                hits += int(hit)
                count = ui.scan_present(frame, i // 9, 1 if hit else 3, True)
                assert count in (0, 1)
                paints += count
            elapsed = (time.ticks_ms() - start) & 0xFFFFFFFF
        finally:
            camera.stop_preview()
    finally:
        ui.scan_end()
finally:
    display.spi_limit(15000000)

after = ui.scan_dma()
print(
    '@@SOAK hz/ms/hits/paints/attempts_s/paints_s',
    hz,
    elapsed,
    hits,
    paints,
    900000 / elapsed,
    1000 * paints / elapsed,
)
assert paints and hits
assert not after['error'] and not after['busy'] and not after['restore_pending']
assert after['completed'] == after['submitted'] == before['completed'] + paints
print('@@PASS dma-soak', after)
