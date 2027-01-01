# SPDX-License-Identifier: MIT
"""Display public QR grids on a spare Linux VT without a desktop."""

import argparse
import fcntl
import os
import signal
import time
from pathlib import Path

FB = Path('/sys/class/graphics/fb0')


def render(rows, width, height, max_scale=None, offset=0, *, offset_y=0):
    n = len(rows)
    if not 21 <= n <= 185 or any(len(r) != n or set(r) - {'0', '1'} for r in rows):
        raise ValueError('Expected a square QR grid with quiet zone')
    scale = min(width, height) // n
    if max_scale is not None:
        scale = min(scale, max_scale)
    if scale < 1:
        raise ValueError('Grid too large')
    left, top = (width - scale * n) // 2, (height - scale * n) // 2
    left += offset
    top += offset_y
    if left < 0 or left + scale * n > width or top < 0 or top + scale * n > height:
        raise ValueError("QR extends past display edge")
    frame = bytearray(b'\xff' * (width * height * 4))
    for y, row in enumerate(rows):
        line = b''.join((b'\0' if v == '1' else b'\xff') * (4 * scale) for v in row)
        for j in range(scale):
            pos = ((top + y * scale + j) * width + left) * 4
            frame[pos : pos + len(line)] = line
    return frame


def sequence(text, scale, offset, dark=0, light=255, *, offset_y=0):
    if not 0 <= dark <= light <= 255:
        raise ValueError('Expected 0 <= dark <= light <= 255')
    palette = bytes.maketrans(bytes([0, 255]), bytes([dark, light]))
    grids = text.strip().split('\n\n')
    if len(grids) > 32:
        raise ValueError('Too many QR frames')
    return [
        render(grid.splitlines(), 1024, 600, scale, offset, offset_y=offset_y).translate(palette)
        for grid in grids
    ]


def play(fd, frames, seconds, fps):
    """Keep phase with the source clock even if a framebuffer write runs late."""
    start = time.monotonic()
    count = seconds * fps if len(frames) > 1 else 1
    i = writes = 0
    while i < count:
        frame = frames[i % len(frames)]
        if os.pwrite(fd, frame, 0) != len(frame) or os.pread(fd, len(frame), 0) != frame:
            raise RuntimeError('Framebuffer readback failed')
        writes += 1
        deadline = start + (i + 1) * seconds / count
        time.sleep(max(0, deadline - time.monotonic()))
        # Skip expired slots instead of flashing them back to back.
        i = max(i + 1, int((time.monotonic() - start) * fps))
    return writes, count - writes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('seconds', type=int)
    parser.add_argument('--scale', type=int, choices=range(1, 17))
    parser.add_argument('--offset', type=int, default=0)
    parser.add_argument('--offset-y', type=int, default=0, help='Pixels below center')
    parser.add_argument('--fps', type=int, choices=range(1, 21), default=5)
    parser.add_argument('--dark', type=int, default=0, help='Module gray value (0..255)')
    parser.add_argument('--light', type=int, default=255, help='Background gray value (0..255)')
    args = parser.parse_args()
    if not 1 <= args.seconds <= 600 or os.ttyname(0) != '/dev/tty8':
        parser.error('Run via openvt on spare tty8 for 1 to 600 seconds')
    if [
        (FB / name).read_text().strip() for name in ('virtual_size', 'bits_per_pixel', 'stride')
    ] != ['1024,600', '32', '4096']:
        raise RuntimeError('Expected 1024x600 packed 32-bit framebuffer')
    frames = sequence(
        Path(__file__).with_name('bench-qr.txt').read_text(),
        args.scale,
        args.offset,
        args.dark,
        args.light,
        offset_y=args.offset_y,
    )

    def stop(*_):
        raise SystemExit

    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, stop)
    with open('/dev/fb0', 'r+b', buffering=0) as fb:
        fcntl.ioctl(0, 0x4B3A, 1)  # KDSETMODE, KD_GRAPHICS
        try:
            (FB / 'blank').write_text('0')
            writes, skipped = play(fb.fileno(), frames, args.seconds, args.fps)
        finally:
            fcntl.ioctl(0, 0x4B3A, 0)  # KD_TEXT
    print(f'Verified {writes} framebuffer writes and skipped {skipped} expired slots.')


if __name__ == '__main__':
    main()
