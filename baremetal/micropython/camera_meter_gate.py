# SPDX-License-Identifier: MIT
# Full-size Pico. Use one static public address at gray 255.
import camera, gc


def meter_gate():
    camera.init()
    assert camera.meter() is None
    means = []
    for lines in (61, 244, None):
        gc.collect()
        options = {} if lines is None else {'exposure_lines': lines}
        camera.start_preview(**options)
        try:
            start = camera.meter()
            assert start['sensor_submissions'] == 0 and start['frame'] == 1
            assert start['raw_wait_us'] is None and start['isp_us'] is None
            assert start['feedback_us'] > 0
            assert start['sensor_i2c_hz'] in (100000, 375000)
            for number in range(1, 17):
                camera.next_preview()
                m = camera.meter()
                actual = camera.settings()
                assert m == camera.meter()
                assert m['frame'] == number and m['manual'] == (lines is not None)
                assert m['sensor_i2c_hz'] == start['sensor_i2c_hz']
                assert m['feedback_us'] > 0
                if number == 1:
                    assert m['raw_wait_us'] is None and m['isp_us'] is None
                else:
                    assert m['raw_wait_us'] >= 0 and m['isp_us'] > 0
                assert 30000 <= m['sensor_period_us'] <= 40000
                assert 0 <= m['ae_mean_q8'] <= 255 * 256
                assert 0 <= m['ae_p05'] <= m['ae_p50'] <= m['ae_p95'] <= 255
                assert m['exposure_lines'] == actual['exposure_lines']
                assert m['gain_code'] == actual['gain_code']
                assert 1 <= m['suggested_lines'] <= 1352
                assert 128 <= m['suggested_gain_code'] <= 99614
                assert 0 < m['exposure_us'] < m['sensor_period_us']
                if lines is not None:
                    assert m['exposure_lines'] == lines and m['sensor_submissions'] == 1
                if number in (1, 16):
                    print('@@METER', m)
            means.append(m['ae_mean_q8'])
        finally:
            camera.stop_preview()
        assert camera.meter() is None
    assert means[1] > means[0]
    print('@@METER_PASS')


meter_gate()
