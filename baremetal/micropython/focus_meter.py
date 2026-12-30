# SPDX-License-Identifier: MIT
# Aim at a stationary public QR. Compare scores only at the same distance
# and lighting. No images or QR payloads leave the board.
import camera, display, time, ui, qr

ui.init()
camera.init()


def sharpness(frame):
    # Compare squared short and long gradients in the central field.
    # Reject flat fields before normalizing by local contrast.
    near = far = 0
    for y in range(144, 336, 5):
        for i in range(640 * y + 224, 640 * y + 416, 5):
            a = frame[i]
            dx = frame[i + 1] - a
            dy = frame[i + 640] - a
            near += dx * dx + dy * dy
            dx = frame[i + 6] - a
            dy = frame[i + 3840] - a
            far += dx * dx + dy * dy
    return 1000 * near // far if far > 1000000 else 0


def bar(y, value, color):
    width = display.WIDTH
    n = width * value // (value + 75)
    row = color * n + b'\x10\x82' * (width - n)
    display.blit(0, y, width, 6, row * 6)


scores = []
hits = 0
peak = 0
try:
    camera.start_preview()
    start = time.ticks_ms()
    while ((time.ticks_ms() - start) & 0xFFFFFFFF) < globals().get('DURATION_MS', 10000):
        frame = camera.next_preview()
        score = sharpness(frame)
        hit = qr.decode(frame[:307200], 640, 480) is not None
        hits += int(hit)
        scores.append(score)
        if len(scores) >= 3:
            score = sorted(scores[-3:])[1]
            peak = max(peak, score)
        display.blit_nv12(frame)
        bar(226, score, b'\x07\xe0' if hit else b'\xfd\x00')
        bar(234, peak, b'\x07\xff')
        if len(scores) % 10 == 0:
            print("@@SHARPNESS", len(scores), score, peak, hits)
        if display.buttons():
            break
finally:
    camera.stop_preview()
    display.fill(0)
if scores:
    print(
        '@@FOCUS median peak last hits total',
        sorted(scores)[len(scores) // 2],
        peak,
        score,
        hits,
        len(scores),
    )
