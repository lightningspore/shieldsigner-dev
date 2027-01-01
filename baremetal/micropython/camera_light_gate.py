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
        started = time.ticks_ms()
        preview = globals().get('PREVIEW', {})
        camera.start_preview(**preview)
        first = camera.timings()
        for number in range(COUNT):
            t0 = time.ticks_ms()
            frame = camera.next_preview()
            t1 = time.ticks_ms()
            payload = qr.decode_preview(frame[:307200], 640, 480) if DECODE else None
            t2 = time.ticks_ms()
            value = camera.settings()
            if 'exposure_lines' in preview:
                assert value['exposure_lines'] == preview['exposure_lines']
                assert value['gain_code'] == preview.get('gain_code', 128)
            hit = 0
            if payload is not None:
                digest = hashlib.sha256(payload).hexdigest()
                assert digest in EXPECTED, 'Unexpected symbol'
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
    print('@@LIGHT_START', first['first_isp_us'], first['capture_us'])
    for sample in samples:
        print('@@LIGHT_ROW', *sample)
    print('@@LIGHT_END', len(samples))


light_gate()
