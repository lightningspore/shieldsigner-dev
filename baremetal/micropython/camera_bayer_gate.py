# SPDX-License-Identifier: MIT
# Full Pico preview. Use the public address target. No image data leaves the unit.
import camera, gc


def check_profiles():
    camera.init()
    assert camera.meter() is None
    for bad in (-1, 0, 49, 51, 75, 150, 51199, 51201, 102400):
        try:
            camera.start_preview(bayer_nr_iso=bad)
        except ValueError:
            assert camera.preview_status() == (False, 0)
        else:
            camera.stop_preview()
            raise AssertionError('Invalid Bayer ISO accepted')

    for iso in [0] + [50 << n for n in range(11)] + [0]:
        gc.collect()
        options = {'bayer_nr_iso': iso} if iso else {}
        camera.start_preview(exposure_lines=122, gain_code=128, **options)
        try:
            for frame in (1, 2):
                assert len(camera.next_preview()) == 460800
                m = camera.meter()
                assert m['frame'] == frame and m['bayer_nr_iso'] == iso
                assert m['manual'] and m['gain_code'] == 128 and m['exposure_lines'] == 122
        finally:
            camera.stop_preview()
        assert camera.meter() is None and camera.preview_status() == (False, 0)
    print('@@PASS camera-bayer')


check_profiles()
