# SPDX-License-Identifier: MIT
# Full Pico. Static public QR on a dim panel, no decoding or retained pixels.
import camera, gc


def check_flicker():
    camera.init()
    before = camera.settings()
    try:
        for bad in (-1, 1, 49, 51, 59, 61, 120):
            try:
                camera.settings(flicker_hz=bad, exposure_seed=10)
            except ValueError:
                assert camera.settings()['flicker_hz'] == before['flicker_hz']
                assert camera.settings()['exposure_seed'] == before['exposure_seed']
            else:
                raise AssertionError('Invalid frequency accepted')
        for hz in (50, 60, 0, 50):
            camera.settings(flicker_hz=hz, exposure_seed=122, ae_target=0)
            assert camera.settings()['flicker_hz'] == hz
            gc.collect()
            camera.start_preview()
            try:
                try:
                    camera.settings(flicker_hz=60 if hz == 50 else 50)
                except ValueError:
                    assert camera.settings()['flicker_hz'] == hz
                else:
                    raise AssertionError('Changed frequency with preview open')
                exposures = []
                for _ in range(20):
                    camera.next_preview()
                    current = camera.settings()
                    assert 1 <= current['exposure_lines'] <= 1352
                    assert 128 <= current['gain_code'] <= 99614
                    exposures.append(current['exposure_lines'])
                print('@@FLICKER', hz, *exposures)
            finally:
                camera.stop_preview()
            assert camera.preview_status() == (False, 0)
    finally:
        camera.settings(
            flicker_hz=before['flicker_hz'],
            exposure_seed=before['exposure_seed'],
            ae_target=before['ae_target'],
        )
    print('@@FLICKER_PASS')


check_flicker()
