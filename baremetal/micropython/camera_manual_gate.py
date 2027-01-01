# SPDX-License-Identifier: MIT
# Full Pico. Run against a public address, 0/255. No pixels leave the device.
import camera, gc


def fixed(lines, gain, **color):
    options = {'exposure_lines': lines}
    if gain is not None:
        options['gain_code'] = gain
    options.update(color)
    gc.collect()
    camera.start_preview(**options)
    try:
        samples = []
        for i in range(12):
            y = camera.next_preview()
            controls = camera.settings()
            assert controls['exposure_lines'] == lines
            assert controls['gain_code'] == (gain or 128)
            samples.append(
                sum(y[j * 640 + x] for j in range(120, 360, 16) for x in range(160, 480, 16)) // 300
            )
        print('@@MANUAL', lines, gain or 128, *samples)
        return sum(samples[2:]) // 10
    finally:
        camera.stop_preview()


def check_manual():
    camera.init()
    before = camera.settings()
    try:
        for bad in (
            {'exposure_lines': 0},
            {'exposure_lines': -1},
            {'exposure_lines': 1353},
            {'gain_code': 128},
            {'exposure_lines': 122, 'gain_code': 127},
            {'exposure_lines': 122, 'gain_code': 99615},
        ):
            try:
                camera.start_preview(**bad)
            except ValueError:
                assert camera.preview_status() == (False, 0)
            else:
                raise AssertionError('Accepted invalid manual controls')
        fixed(1, 128)
        small = fixed(61, None)
        normal = fixed(122, 128)
        long = fixed(244, 128)
        high = fixed(122, 256)
        assert small + 6 < normal and normal + 6 < min(long, high)
        assert fixed(122, 128, brightness=160) > normal + 15
        fixed(1352, 99614)
        assert abs(fixed(122, 128) - normal) < 10
        camera.start_preview()
        camera.next_preview()
        first = camera.settings()
        assert first['exposure_lines'] == before['exposure_seed'] and first['gain_code'] == 128
        for i in range(6):
            camera.next_preview()
        after = camera.settings()
        assert after['exposure_lines'] != first['exposure_lines'] or after['gain_code'] != 128
        print('@@MANUAL_AUTO', after['exposure_lines'], after['gain_code'])
    finally:
        camera.stop_preview()
    assert camera.preview_status() == (False, 0)
    print('@@MANUAL_PASS')


check_manual()
