# SPDX-License-Identifier: MIT
# Full Pico. Show a stationary public gray-24 target. No image leaves the board.
import camera, machine, time


def scan_timing_gate():
    assert machine.last_reset() is None
    camera.init()
    assert camera.meter() is None
    try:
        camera.adjust_scan_timing()
        raise AssertionError('Inactive preview accepted scan timing')
    except OSError:
        pass

    # Manual gain is deliberately in the eligible range. The automatic
    # session after it must make a fresh decision using its own controls.
    for options in ({'exposure_lines': 1224, 'gain_code': 3840}, {}, {'exposure_lines': 122}):
        camera.start_preview(**options)
        try:
            start = camera.meter()
            assert start['frame_lines'] == 1360
            assert not camera.adjust_scan_timing()  # manual or initial unity gain
            for i in range(20):
                camera.next_preview()
            before = camera.meter()
            if options:
                assert not camera.adjust_scan_timing()
                assert camera.meter()['sensor_period_us'] == start['sensor_period_us']
                continue
            assert 24 * 128 <= before['gain_code'] < 48 * 128
            assert camera.adjust_scan_timing()
            after = camera.meter()
            assert not camera.adjust_scan_timing()
            assert after['frame_lines'] == 1408
            assert after['sensor_period_us'] == (before['sensor_period_us'] * 1408 + 680) // 1360
            for key in ('exposure_lines', 'exposure_us', 'gain_code', 'sensor_submissions'):
                assert after[key] == before[key]
            for i in range(4):
                camera.next_preview()
            # Control settling can skip sensor frames. Only compare adjacent
            # completions on the steady path with the configured period.
            gaps = []
            last = time.ticks_ms()
            for i in range(32):
                camera.next_preview()
                now = time.ticks_ms()
                elapsed = (now - last) & 0xFFFFFFFF
                if 30 <= elapsed <= 40:
                    gaps.append(elapsed)
                last = now
            assert len(gaps) >= 16
            actual = 1000 * sum(gaps) // len(gaps)
            assert abs(actual - after['sensor_period_us']) < 600
            print(
                '@@SCAN_PERIOD',
                before['sensor_period_us'],
                after['sensor_period_us'],
                actual,
                len(gaps),
            )
        finally:
            camera.stop_preview()
        assert camera.preview_status() == (False, 0)
    assert camera.meter() is None and machine.last_reset() is None
    print('@@PASS camera-scan-timing')


scan_timing_gate()
