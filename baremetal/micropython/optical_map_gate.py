# SPDX-License-Identifier: MIT
# Sparse numeric measurements of public bench patterns. Never export the camera image.
import camera


def markers(frame):
    width, height, step = 160, 120, 4
    mask = bytearray(width * height)
    for y in range(height):
        for x in range(width):
            mask[y * width + x] = int(frame[(y * 640 + x) * step] < 70)
    points = []
    for start in range(len(mask)):
        if not mask[start]:
            continue
        stack = [start]
        mask[start] = 0
        sx = sy = n = 0
        clipped = False
        while stack:
            j = stack.pop()
            x = j % width
            y = j // width
            if x == 0 or x == width - 1 or y == 0 or y == height - 1:
                clipped = True
            sx += x
            sy += y
            n += 1
            for k in (j - width, j + width, j - 1, j + 1):
                if 0 <= k < len(mask) and mask[k] and abs(k % width - x) < 2:
                    mask[k] = 0
                    stack.append(k)
        if not clipped and 12 <= n <= 250:
            points.append((n, sx * step // n, sy * step // n))
            assert len(points) <= 50
    return points


def sample():
    camera.init()
    try:
        if not LOCATIONS:
            camera.start_preview(exposure_lines=300, gain_code=128)
            for i in range(6):
                frame = camera.next_preview()
            return markers(frame)
        camera.start_preview(exposure_lines=1224, gain_code=1450)
        values = [[0, 0, 0] for point in LOCATIONS]
        for i in range(12):
            frame = camera.next_preview()
            if i < 6:
                continue
            for j, (x, y) in enumerate(LOCATIONS):
                luma = cb = cr = 0
                for row in range(y - 6, y + 7, 2):
                    for col in range(x - 6, x + 7, 2):
                        luma += frame[row * 640 + col]
                        pos = 307200 + row // 2 * 640 + (col & ~1)
                        cb += frame[pos]
                        cr += frame[pos + 1]
                values[j][0] += luma
                values[j][1] += cb
                values[j][2] += cr
        # 49 samples per patch on each of six frames.
        return [[(v + 147) // 294 for v in row] for row in values]
    finally:
        camera.stop_preview()


measurement = sample()
assert camera.preview_status() == (False, 0)
print('@@OPTICAL_MAP', measurement)
