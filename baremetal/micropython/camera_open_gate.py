# SPDX-License-Identifier: MIT
# Full Pico, bench_fixtures.py address at gray 255, scale 13, offset -128.
import camera, gc, hashlib, qr, time

EXPECTED = 'fbd4e670ed5f1bc3a0b335b7c5d3886a4fc582d0045c6beef617eb56ad946b2c'


def opening():
    started = time.ticks_ms()
    camera.start_preview()
    try:
        timing = camera.timings()
        first, ready = timing['first_isp_us'], timing['capture_us']
        assert 0 < first <= ready
        frame = camera.next_preview()
        assert len(frame) == 460800
        payload = qr.decode_preview(frame[:307200], 640, 480)
        decoded = (time.ticks_ms() - started) & 0xFFFFFFFF
        assert payload is not None and hashlib.sha256(payload).hexdigest() == EXPECTED
        assert camera.meter()['frame'] == 1
        frame = camera.next_preview()
        assert camera.meter()['frame'] == 2
        second = (time.ticks_ms() - started) & 0xFFFFFFFF
        return first, ready, ready - first, decoded, second
    finally:
        camera.stop_preview()


def gate():
    camera.init()
    opening()  # Initialize the decoder's immutable tables before checking the heap.
    gc.collect()
    baseline = camera.settings()['rust_heap_bytes']
    for index in range(20):
        print('@@OPEN', *opening())
        gc.collect()
        assert camera.preview_status() == (False, 0) and camera.meter() is None
        assert camera.settings()['rust_heap_bytes'] == baseline
        if index in (5, 19):
            assert len(camera.capture()) == 460800
            assert camera.settings()['rust_heap_bytes'] == baseline
            print('@@STILL', camera.timings()['capture_us'])
    print('@@PASS camera-open')


gate()
