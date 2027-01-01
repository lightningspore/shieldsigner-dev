# SPDX-License-Identifier: MIT
# Full Pico, public address at gray 255. Isolate CPU submission and DMA completion.
import camera, display, gc, time, ui


def measure():
    assert display.WIDTH == 320
    ui.init()
    ui.overlays(0, 0)
    ui.overlays(5)
    ui.overlays(2)
    camera.init()
    before = ui.scan_dma()
    assert not before['busy'] and not before['error'] and not before['restore_pending']
    submit = []
    finish = []
    ui.scan_begin('Public test')
    try:
        gc.collect()
        camera.start_preview(exposure_lines=122)
        try:
            # Keep ownership of the same completed, uncached ISP plane throughout.
            frame = camera.next_preview()
            for i in range(65):
                start = time.ticks_ms()
                status = ui.scan_present(frame, 35, 1, True)
                submitted = time.ticks_ms()
                assert status == 1
                while ui.scan_dma()['busy']:
                    assert (time.ticks_ms() - start) & 0xFFFFFFFF < 600
                    time.sleep_ms(1)
                completed = time.ticks_ms()
                if i:  # Exclude the first update.
                    submit.append((submitted - start) & 0xFFFFFFFF)
                    finish.append((completed - start) & 0xFFFFFFFF)
            assert camera.meter()['frame'] == 1
        finally:
            camera.stop_preview()
    finally:
        ui.scan_end()
    after = ui.scan_dma()
    assert after['completed'] == after['submitted'] == before['completed'] + 65
    assert not after['busy'] and not after['error'] and not after['restore_pending']
    for name, samples in (('submit', submit), ('finish', finish)):
        print(
            '@@PAINT count/min/max/sum_ms',
            name,
            len(samples),
            min(samples),
            max(samples),
            sum(samples),
        )
    print('@@PASS camera-paint', display.status()['spi_divisor'])


measure()
