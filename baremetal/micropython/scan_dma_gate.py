# SPDX-License-Identifier: MIT
# Full Pico only. Exercise real PL330/SPI progress with public NV12 fields.
import ui, time, display, gc

assert display.WIDTH == 320
ui.init()
ui.overlays(0, 0)
ui.overlays(2)
ui.overlays(5)
frame = bytearray(bytes([128]) * 460800)
before = ui.scan_dma()
assert not before['busy'] and not before['error']
for cycle in range(4):
    ui.scan_begin('Preview DMA')
    try:
        frame[:307200] = bytes([235]) * 307200
        start = time.ticks_ms()
        assert ui.scan_present(frame, 30, 1, True) == 1
        launch = (time.ticks_ms() - start) & 0xFFFFFFFF
        first = ui.scan_dma()
        assert first['busy'] and not first['error']
        frame[:307200] = bytes([16]) * 307200
        assert ui.scan_present(frame, 40, 2, True) == 0
        assert ui.scan_state()['frames'] == 1 and ui.scan_state()['progress'] == 30
        center = (120 * 320 + 160) * 2
        assert bytes(ui.framebuffer()[center : center + 2]) == b'\xff\xff'
        time.sleep_ms(20)
        second = ui.scan_dma()
        assert first['bytes_sent'] < second['bytes_sent'] < 153600
        while ui.scan_dma()['busy']:
            time.sleep_ms(1)
            assert (time.ticks_ms() - start) & 0xFFFFFFFF < 600
        elapsed = (time.ticks_ms() - start) & 0xFFFFFFFF
        assert not ui.scan_dma()['error']
        assert ui.scan_present(frame, 60, 1, True) == 1
        assert bytes(ui.framebuffer()[center : center + 2]) == b'\0\0'
        print('@@DMA_TIMING launch/total', launch, elapsed)
    finally:
        ui.scan_end()
    assert not any(ui.framebuffer())
    after = ui.scan_dma()
    assert not after['busy'] and not after['error'] and not after['restore_pending']
    assert after['submitted'] == after['completed'] == before['completed'] + 2 * (cycle + 1)
    gc.collect()
print('@@PASS scan-dma', after)
