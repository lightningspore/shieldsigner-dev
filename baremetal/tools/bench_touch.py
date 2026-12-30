# SPDX-License-Identifier: MIT
"""Local, public QR touchscreen for the 1024x600 Linux bench. Standard library only."""

import fcntl
import os
from pathlib import Path
import select
import signal
import struct
import time
import zipfile

W, H, RAIL = 1024, 600, 320
TOP, PITCH = 74, 62
CHOICES = (
    'Animated PSBT',
    'Testnet PSBT',
    'SeedQR  ·  12 words',
    'SeedQR  ·  24 words',
    'Testnet address',
    'Text message',
)
SPEEDS = (1, 2, 3, 4, 5, 6, 8, 10, 12)
SIZES = ('Small', 'Medium', 'Large')
EVENT = struct.Struct('@llHHi')
SYS = Path('/sys/class')


def touch_path():
    for path in (SYS / 'input').glob('event*'):
        ids = path / 'device/id'
        if [(ids / key).read_text().strip() for key in ('vendor', 'product')] == ['0484', '5750']:
            return '/dev/input/' + path.name
    raise RuntimeError('MPI7002 touch controller not connected')


def axis(fd, code):
    return struct.unpack('6i', fcntl.ioctl(fd, 0x80184540 + code, bytes(24)))[:3]


class Touch:
    """Use the primary contact only. Commit taps on release, never auto-repeat."""

    def __init__(self, x=0, y=0):
        self.x, self.y = x, y
        self.down = False
        self.press = None
        self.dropped = False

    def feed(self, kind, code, value, now):
        if (kind, code) == (0, 3):
            self.press = None
            self.dropped = True
        elif kind == 3 and code == 0:
            self.x = value
        elif kind == 3 and code == 1:
            self.y = value
        elif kind == 1 and code == 330:
            self.down = bool(value)
            if not self.down:
                self.dropped = False
        elif (kind, code) == (0, 0) and not self.dropped:
            if self.down and self.press is None:
                self.press = (self.x, self.y, now)
            elif self.press:
                x, y, start = self.press
                if abs(x - self.x) > 35 or abs(y - self.y) > 35:
                    self.press = None
                    self.dropped = self.down
                elif not self.down:
                    self.press = None
                    return (x, y, now - start)
        return None


class Menu:
    def __init__(self):
        self.rotation = 0
        self.choice = 0
        self.speed = SPEEDS.index(5)
        self.size = 2
        self.paused = False

    @property
    def animated(self):
        return self.choice < 2

    def tap(self, x, y, duration=0):
        x -= W - RAIL
        if not 0 <= x < RAIL or not 0 <= y < H:
            return
        for turn in range(self.rotation):
            x, y = y, (H if turn % 2 else RAIL) - 1 - x
        wide = self.rotation % 2
        width = H if wide else RAIL
        if y < 70 and x >= width - 80 and duration >= 1.5:
            return 'exit'
        if y < 70 and width - 150 <= x < width - 80:
            self.rotation = (self.rotation + 1) % 4
            return 'rotate'
        if wide and TOP <= y < TOP + 140:
            self.choice = 3 * ((y - TOP) // 70) + x // 200
        elif not wide and TOP <= y < TOP + PITCH * len(CHOICES):
            self.choice = (y - TOP) // PITCH
        else:
            if not ((226 <= y < 296 and 140 <= x < 460) if wide else 462 <= y < 540):
                return None
            if wide:
                x -= 140
            step = -1 if x < 83 else 1 if x >= 237 else 0
            if self.animated:
                if not step:
                    self.paused = not self.paused
                self.speed = min(len(SPEEDS) - 1, max(0, self.speed + step))
            else:
                self.size = (self.size + 1) % 3 if not step else min(2, max(0, self.size + step))
            return 'update'
        self.paused = False
        return 'restart'

    def panel(self):
        if self.animated:
            return f'r{self.rotation}p{self.choice}-{self.speed}-{int(self.paused)}'
        return f'r{self.rotation}p{self.choice}-{self.size}'

    def frames(self, archive):
        group = f'q{self.choice}-' if self.animated else f'q{self.choice}-{self.size}-'
        names = sorted(n for n in archive.namelist() if n.startswith(group))
        if not 1 <= len(names) <= 32:
            raise ValueError('Invalid public frame sequence')
        return [archive.read(n) for n in names]


def compose(left, right):
    if len(left) != (W - RAIL) * H * 4 or len(right) != RAIL * H * 4:
        raise ValueError('Invalid dimensions')
    result = bytearray(W * H * 4)
    for y in range(H):
        a = y * (W - RAIL) * 4
        b = y * RAIL * 4
        result[a + b : a + b + (W - RAIL) * 4] = left[a : a + (W - RAIL) * 4]
        result[a + b + (W - RAIL) * 4 : a + b + W * 4] = right[b : b + RAIL * 4]
    return result


def show(fb, fd, archive, touch):
    menu = Menu()
    frames = menu.frames(archive)
    index = 0
    panel = archive.read(menu.panel())
    deadline = time.monotonic()
    while (SYS / 'tty/tty0/active').read_text().strip() == 'tty8':
        now = time.monotonic()
        running = menu.animated and not menu.paused
        if now >= deadline:
            image = compose(frames[index], panel)
            if menu.animated:
                # Loop position, independent of scanner progress.
                length = round((RAIL - 32) * (index + 1) / len(frames))
                for row in range(4):
                    x, y = (156, 217 + row) if menu.rotation % 2 else (16, 452 + row)
                    for turn in reversed(range(menu.rotation)):
                        x, y = (H if turn % 2 else RAIL) - 1 - y, x
                    p = (y * W + W - RAIL + x) * 4
                    stride = (4, 4 * W, -4, -4 * W)[menu.rotation]
                    for pos in range(p, p + length * stride, stride):
                        image[pos : pos + 4] = bytes((188, 230, 81, 255))
            if os.pwrite(fb, image, 0) != len(image):
                raise RuntimeError('Incomplete framebuffer write')
            if running:
                period = 1 / SPEEDS[menu.speed]
                deadline = max(deadline + period, now)
            else:
                deadline = float('inf')
        wait = min(0.5, max(0, deadline - time.monotonic()))
        if not select.select([fd], [], [], wait)[0]:
            if time.monotonic() >= deadline:
                index = (index + 1) % len(frames)
            continue
        batch = os.read(fd, EVENT.size * 64)
        if not batch:
            break
        for sec, usec, kind, code, value in EVENT.iter_unpack(batch):
            tap = touch.feed(kind, code, value, sec + usec / 1e6)
            if tap is None:
                continue
            action = menu.tap(*tap)
            if action == 'exit':
                return
            if action:
                if action == 'restart' or (action == 'update' and not menu.animated):
                    frames = menu.frames(archive)
                    index = 0
                panel = archive.read(menu.panel())
                deadline = time.monotonic()


def main():
    if os.ttyname(0) != '/dev/tty8':
        raise RuntimeError('Requires openvt on spare tty8')
    fbdir = SYS / 'graphics/fb0'
    if [(fbdir / k).read_text().strip() for k in ('virtual_size', 'bits_per_pixel', 'stride')] != [
        '1024,600',
        '32',
        '4096',
    ]:
        raise RuntimeError('Expected packed 1024x600 framebuffer')

    def stop(*_):
        raise SystemExit

    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, stop)
    with open('/dev/fb0', 'r+b', buffering=0) as fb, open(
        touch_path(), 'rb', buffering=0
    ) as inp, zipfile.ZipFile(Path(__file__).with_name('public.zip')) as archive:
        fd = inp.fileno()
        x, lo, hi = axis(fd, 0)
        y, top, bottom = axis(fd, 1)
        if (lo, hi, top, bottom) != (0, W, 0, H):
            raise RuntimeError('Unexpected touch calibration')
        (fbdir / 'blank').write_text('0')
        fcntl.ioctl(0, 0x4B3A, 1)
        try:
            # Keep only the already-open device descriptors in the render loop.
            if os.geteuid() == 0:
                os.setgroups([])
                os.setgid(65534)
                os.setuid(65534)
            show(fb.fileno(), fd, archive, Touch(x, y))
        finally:
            fcntl.ioctl(0, 0x4B3A, 0)


if __name__ == '__main__':
    main()
