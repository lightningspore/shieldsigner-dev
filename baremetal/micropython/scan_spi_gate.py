# SPDX-License-Identifier: MIT
# Full-size Pico only. Time complete 320x240 preview transfers including composition.
import display, ui, time

assert display.WIDTH == 320
ui.init()
for invalid in (9999999, 15000001):
    try:
        display.spi_limit(invalid)
        raise AssertionError('Unbounded display clock')
    except ValueError:
        pass

frame = bytearray(bytes([128]) * 460800)
baseline = display.spi_limit(15000000)
before = ui.scan_dma()
assert not before['busy'] and not before['error']
try:
    ui.scan_begin('SPI timing')
    try:
        for limit in (10000000, 11500000, 12500000, 15000000, 10000000):
            hz = display.spi_limit(limit)
            assert 0 < hz <= limit
            durations = []
            for i in range(12):
                start = time.ticks_ms()
                assert ui.scan_present(frame, 8 * i, 1, True) == 1
                assert ui.scan_dma()['busy']
                divisor = display.status()['spi_divisor']
                assert divisor >= 2 and divisor % 2 == 0
                while ui.scan_dma()['busy']:
                    assert (time.ticks_ms() - start) & 0xFFFFFFFF < 600
                    time.sleep_ms(1)
                elapsed = (time.ticks_ms() - start) & 0xFFFFFFFF
                assert (elapsed + 1) * hz >= 153600 * 8000
                durations.append(elapsed)
            print(
                '@@SPI_HZ divisor/min/max/sum_ms',
                hz,
                divisor,
                min(durations),
                max(durations),
                sum(durations),
            )
        # Switching limits must finish the in-flight transfer first.
        assert ui.scan_present(frame, 99, 1, True) == 1
        display.spi_limit(15000000)
        assert not ui.scan_dma()['busy']
    finally:
        ui.scan_end()
finally:
    restored = display.spi_limit(15000000)
    assert restored == baseline
after = ui.scan_dma()
assert not after['busy'] and not after['error'] and not after['restore_pending']
assert after['submitted'] == after['completed'] == before['completed'] + 61
print('@@PASS spi-sweep', after)
