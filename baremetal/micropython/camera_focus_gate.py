# SPDX-License-Identifier: MIT
# Full Pico, fixed public address at gray 255. No image retention.
import camera, gc


def focus_gate():
    camera.init()
    channels = ('focus_v1', 'focus_v2', 'focus_h1', 'focus_h2')
    assert camera.meter() is None
    for invalid in (None, 0, 1, -1, 'on'):
        try:
            camera.start_preview(focus_meter=invalid)
        except ValueError:
            assert camera.preview_status() == (False, 0)
        else:
            camera.stop_preview()
            raise AssertionError('Invalid focus setting accepted')

    for options in (
        {},
        {'focus_meter': True},
        {'focus_meter': False},
        {'focus_meter': True, 'exposure_lines': 244, 'gain_code': 128, 'bayer_nr_iso': 400},
        {},
    ):
        gc.collect()
        enabled = options.get('focus_meter', False)
        camera.start_preview(**options)
        try:
            first = camera.meter()
            previous = None
            changes = 0
            for number in range(1, 33):
                camera.next_preview()
                m = camera.meter()
                assert m['frame'] == number and m == camera.meter()
                if number == 1:
                    assert tuple(first[k] for k in channels) == tuple(m[k] for k in channels)
                assert 0 < m['awb_red_q8'] < 4096 and 0 < m['awb_blue_q8'] < 4096
                assert m['manual'] == ('exposure_lines' in options)
                assert m['ae_p05'] <= m['ae_p50'] <= m['ae_p95']
                if enabled:
                    current = tuple(m[k] for k in channels)
                    assert all(0 <= v < 225 * (1 << 22) for v in current)
                    changes += previous is not None and current != previous
                    previous = current
                else:
                    assert all(m[k] is None for k in channels)
            if enabled:
                assert changes >= 30 and all(previous)
            print('@@FOCUS', enabled, m['manual'], changes, previous)
        finally:
            camera.stop_preview()
        assert camera.meter() is None
    print('@@FOCUS_PASS')


focus_gate()
