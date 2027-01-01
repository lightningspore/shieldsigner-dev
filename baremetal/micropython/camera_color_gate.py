# SPDX-License-Identifier: MIT
# Full Pico only. Aim at the stationary public address grid, gray 0/255.
import camera, gc


def measure(name, **options):
    gc.collect()
    camera.start_preview(**options)
    try:
        frame = camera.next_preview()
        # Only use the first frame at a common sensor setting.
        assert camera.settings()['exposure_lines'] == 122
        y = [frame[j * 640 + i] for j in range(120, 360, 16) for i in range(160, 480, 16)]
        y.sort()
        uv = [abs(frame[307200 + i] - 128) for j in range(0, 153600, 128) for i in (j, j + 1)]
        stats = (y[15], sum(y) // len(y), y[284], sum(uv) // len(uv), max(uv))
        print('@@COLOR', name, *stats)
        try:
            camera.start_preview(contrast=1)
        except OSError:
            pass
        else:
            raise AssertionError('Reopened active preview')
        assert camera.preview_status() == (True, 1)
        return stats
    finally:
        camera.stop_preview()


def check_colors():
    camera.init()
    before = camera.settings()
    camera.settings(ae_target=0, exposure_seed=122)
    try:
        for bad in ({'contrast': 256}, {'hue': -1}, {'saturation': -20}, {'brightness': 257}):
            try:
                camera.start_preview(**bad)
            except ValueError:
                assert camera.preview_status() == (False, 0)
            else:
                raise AssertionError('Accepted invalid control')
        base = measure('base')
        neutral = measure('neutral', brightness=128)
        bright = measure('bright', brightness=160)
        low = measure('low', brightness=96)
        flat = measure('flat', contrast=64)
        contrast = measure('contrast', contrast=192)
        mono = measure('mono', saturation=0)
        measure('hue', hue=200)
        reset = measure('reset')
        assert abs(neutral[1] - base[1]) <= 10
        assert abs(reset[1] - base[1]) <= 10
        assert bright[1] > neutral[1] + 15 and low[1] < neutral[1] - 10
        assert flat[2] - flat[0] < neutral[2] - neutral[0] < contrast[2] - contrast[0]
        assert mono[4] <= 2
    finally:
        camera.stop_preview()
        camera.settings(ae_target=before['ae_target'], exposure_seed=before['exposure_seed'])
    assert camera.preview_status() == (False, 0)
    print('@@COLOR_PASS')


check_colors()
