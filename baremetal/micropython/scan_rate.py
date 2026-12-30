# SPDX-License-Identifier: MIT
# Sustained optical acquisition + QR only, no LCD or payload assembly.
# Use the public animated fixture. Never print individual fragment data.
import camera, gc, qr, time

camera.init()
gc.collect()
camera.start_preview()
try:
    for i in range(8):
        frame = camera.next_preview()
    for window in range(3):
        hits = changes = acquire = decode = 0
        last = None
        start = time.ticks_ms()
        for i in range(50):
            a = time.ticks_ms()
            frame = camera.next_preview()
            b = time.ticks_ms()
            data = qr.decode_preview(frame[:307200], 640, 480)
            acquire += (b - a) & 0xFFFFFFFF
            decode += (time.ticks_ms() - b) & 0xFFFFFFFF
            if data is not None:
                hits += 1
                changes += int(data != last)
                last = data
        elapsed = (time.ticks_ms() - start) & 0xFFFFFFFF
        print(
            '@@RATE 50 frames ms/capture/decode/hits/changes/fps',
            elapsed,
            acquire,
            decode,
            hits,
            changes,
            50000 / elapsed,
        )
finally:
    camera.stop_preview()
print('@@PASS scan-rate')
