# SPDX-License-Identifier: MIT
# Run only against a public bench grid. Report numerical measurements, never pixels or text.
import camera, gc, qr, time, hashlib


def light_gate():
    camera.init()
    before = camera.settings()
    settings = {'ae_target': TARGET, 'exposure_seed': SEED}
    if globals().get('FLICKER_HZ') is not None:
        settings['flicker_hz'] = FLICKER_HZ
    restore = {key: before[key] for key in settings}
    try:
        camera.settings(**settings)
        gc.collect()
        samples = []
        meters = [] if globals().get('METER') else None
        readers = [] if meters is not None and DECODE and hasattr(qr, 'scan_stats') else None
        rejected = 0
        blue_attempts = blue_hits = 0
        started = time.ticks_ms()
        preview = globals().get('PREVIEW', {})
        focus = [] if preview.get('focus_meter') else None
        camera.start_preview(**preview)
        first = camera.timings()
        for number in range(COUNT):
            t0 = time.ticks_ms()
            frame = camera.next_preview()
            t1 = time.ticks_ms()
            payload = qr.decode_preview(frame[:307200], 640, 480) if DECODE else None
            t2 = time.ticks_ms()
            value = camera.settings()
            if meters is not None:
                m = camera.meter()
                assert m['frame'] == number + 1
                if 'bayer_nr_iso' in preview:
                    assert m['bayer_nr_iso'] == preview['bayer_nr_iso']
                assert m['exposure_lines'] == value['exposure_lines']
                assert m['gain_code'] == value['gain_code']
                if focus is not None:
                    focus.append(
                        (
                            m['frame'],
                            m['awb_red_q8'],
                            m['awb_blue_q8'],
                            m['focus_v1'],
                            m['focus_v2'],
                            m['focus_h1'],
                            m['focus_h2'],
                        )
                    )
                meters.append(
                    (
                        m['frame'],
                        m['sensor_period_us'],
                        m['exposure_us'],
                        m['ae_mean_q8'],
                        m['ae_p05'],
                        m['ae_p50'],
                        m['ae_p95'],
                        m['suggested_lines'],
                        m['suggested_gain_code'],
                        m['sensor_submissions'],
                        int(m['manual']),
                    )
                    + (
                        (m['raw_wait_us'], m['isp_us'], m['feedback_us'])
                        if 'feedback_us' in m
                        else ()
                    )
                )
            if 'exposure_lines' in preview:
                assert value['exposure_lines'] == preview['exposure_lines']
                assert value['gain_code'] == preview.get('gain_code', 128)
            if readers is not None:
                q = qr.scan_stats()
                assert q['frame'] == number + 1
                rejected += q.get('rejected', 0)
                if q.get('blue'):
                    assert q['readers'] & 4
                    blue_attempts += 1
                    blue_hits += int(q['path'] == 3)
                readers.append(
                    (
                        q['frame'],
                        q['path'],
                        q['readers'],
                        q['calls'],
                        q['format'],
                        q['inverted'],
                        q['reader_us'],
                        q['total_us'],
                    )
                )
            hit = 0
            if payload is not None:
                digest = hashlib.sha256(payload).hexdigest()
                if digest not in EXPECTED:
                    if readers is not None:
                        print(
                            '@@LIGHT_UNEXPECTED',
                            *readers[-1],
                            value['exposure_lines'],
                            value['gain_code'],
                        )
                    raise AssertionError('Unexpected symbol')
                hit = EXPECTED.index(digest) + 1
            # Central 320x240 sampling grid. Keep work small relative to one 33 ms frame.
            pixels = [frame[y * 640 + x] for y in range(120, 360, 16) for x in range(160, 480, 16)]
            pixels.sort()
            samples.append(
                (
                    (t2 - started) & 0xFFFFFFFF,
                    (t1 - t0) & 0xFFFFFFFF,
                    (t2 - t1) & 0xFFFFFFFF,
                    value['exposure_lines'],
                    value['gain_code'],
                    hit,
                    pixels[15],
                    sum(pixels) // len(pixels),
                    pixels[284],
                )
            )
    finally:
        camera.stop_preview()
        camera.settings(**restore)
    assert camera.preview_status() == (False, 0)
    if readers is not None:
        if 'blue' in q:
            print('@@LIGHT_BLUE', blue_attempts, blue_hits)
        if 'rejected' in q:
            print('@@LIGHT_REJECTED', rejected)
        assert qr.scan_stats() is None
        for row in readers:
            print('@@LIGHT_READER', *row)
    print('@@LIGHT_START', first['first_isp_us'], first['capture_us'])
    for sample in samples:
        print('@@LIGHT_ROW', *sample)
    if meters is not None:
        for row in meters:
            print('@@LIGHT_METER', *row)
    if focus is not None:
        for row in focus:
            print('@@LIGHT_FOCUS', *row)
    print('@@LIGHT_END', len(samples))


light_gate()
