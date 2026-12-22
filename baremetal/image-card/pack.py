"""Pack an already indexed 160x120, 16-color PNG as card bytes."""

import sys
from pathlib import Path

from PIL import Image

im = Image.open(sys.argv[1])
if im.size != (160, 120) or im.mode != 'P' or im.getextrema()[1] > 15:
    raise ValueError('Expected an indexed 160x120 picture with indices 0..15')
pal = bytes(im.getpalette()[:48]).ljust(48, b'\0')
data = bytearray()
for i in range(0, 48, 3):
    r, g, b = pal[i : i + 3]
    data.extend(((r >> 3) << 11 | (g >> 2) << 5 | (b >> 3)).to_bytes(2, 'big'))
px = im.tobytes()
data.extend((a << 4) | b for a, b in zip(px[::2], px[1::2], strict=True))
a = b = 0
for v in data:
    a = (a + v) % 255
    b = (b + a) % 255
Path(sys.argv[2]).write_bytes(b'SSP1' + bytes([a, b]) + bytes(42) + data)
