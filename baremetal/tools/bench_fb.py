# SPDX-License-Identifier: MIT
"""Display public QR grids on a spare Linux VT without a desktop."""

import argparse
import fcntl
import os
import signal
import time
from pathlib import Path

FB = Path('/sys/class/graphics/fb0')


def render(rows, width, height, max_scale=None, offset=0):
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
    if left < 0 or left + scale * n > width:
        raise ValueError("QR extends past display edge")
    frame = bytearray(b'\xff' * (width * height * 4))
    for y, row in enumerate(rows):
        line = b''.join((b'\0' if v == '1' else b'\xff') * (4 * scale) for v in row)
        for j in range(scale):
            pos = ((top + y * scale + j) * width + left) * 4
            frame[pos : pos + len(line)] = line
    return frame


def sequence(text, scale, offset, dark=0, light=255):
    if not 0 <= dark <= light <= 255:
        raise ValueError('Expected 0 <= dark <= light <= 255')
    palette = bytes.maketrans(bytes([0, 255]), bytes([dark, light]))
    grids = text.strip().split('\n\n')
    if len(grids) > 32:
        raise ValueError('Too many QR frames')
    return [
        render(grid.splitlines(), 1024, 600, scale, offset).translate(palette) for grid in grids
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('seconds', type=int)
    parser.add_argument('--scale', type=int, choices=range(1, 17))
    parser.add_argument('--offset', type=int, default=0)
    parser.add_argument('--fps', type=int, choices=range(1, 13), default=5)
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
    )

    def stop(*_):
        raise SystemExit

    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, stop)
    with open('/dev/fb0', 'r+b', buffering=0) as fb:
        fcntl.ioctl(0, 0x4B3A, 1)  # KDSETMODE, KD_GRAPHICS
        try:
            (FB / 'blank').write_text('0')
            start = time.monotonic()
            count = args.seconds * args.fps if len(frames) > 1 else 1
            for i in range(count):
                frame = frames[i % len(frames)]
                if (
                    os.pwrite(fb.fileno(), frame, 0) != len(frame)
                    or os.pread(fb.fileno(), len(frame), 0) != frame
                ):
                    raise RuntimeError('Framebuffer readback failed')
                time.sleep(max(0, start + (i + 1) * args.seconds / count - time.monotonic()))
        finally:
            fcntl.ioctl(0, 0x4B3A, 0)  # KD_TEXT


if __name__ == '__main__':
    main()
