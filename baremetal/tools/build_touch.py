# SPDX-License-Identifier: MIT
"""Pre-render the public bench touchscreen assets off the Linux host."""

from functools import cache
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from PIL import Image, ImageDraw, ImageFont
from embit import bip39
from embit.wordlists.bip39 import WORDLIST
import segno
from urtypes.crypto import PSBT

import bench_fb
import bench_fixtures
import bench_touch as ui
import demo_fixtures as demo
import qr_screen

OUT = Path(__file__).resolve().parents[1] / 'build/touch'
NAVY = '#101c2c'
MINT = '#51e6bc'
WHITE = '#f5faff'
MUTED = '#adbed3'


@cache
def font(size):
    for path in (
        '/System/Library/Fonts/Supplemental/Arial Bold.ttf',
        '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
    ):
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    raise RuntimeError('Install Arial Bold or DejaVu Sans Bold')


def panel(menu):
    wide = menu.rotation % 2
    w, h = (ui.H, ui.RAIL) if wide else (ui.RAIL, ui.H)
    im = Image.new('RGBA', (w, h), NAVY)
    d = ImageDraw.Draw(im)

    def label(x, y, s, size=19, color=WHITE, anchor='lm'):
        d.text((x, y), s, font=font(size), fill=color, anchor=anchor)

    d.line(
        [(19, 22), (33, 17), (47, 22), (46, 37), (41, 46), (33, 51), (25, 46), (20, 37), (19, 22)],
        MINT,
        3,
    )
    d.line([(26, 33), (32, 39), (41, 28)], MINT, 3)
    label(55, 26, 'ShieldSigner', 17)
    label(59, 49, 'QR DEMO', 13, MINT)
    d.rounded_rectangle((w - 80, 12, w - 12, 58), 12, '#243449')
    label(w - 46, 35, 'Hold exit', 13, MUTED, 'mm')
    d.rounded_rectangle((w - 145, 12, w - 87, 58), 12, '#243449')
    label(w - 116, 35, 'Rotate', 13, MINT, 'mm')
    if wide:
        label(295, 35, 'PUBLIC DEMO  /  NEVER FUND', 14, '#ffd18b', 'mm')
    for i, title in enumerate(ui.CHOICES):
        if wide:
            x = 100 + 200 * (i % 3)
            y = ui.TOP + 35 + 70 * (i // 3)
            active = i == menu.choice
            d.rounded_rectangle((x - 94, y - 30, x + 94, y + 30), 12, MINT if active else '#1d3046')
            label(x, y, title, 15, NAVY if active else WHITE, 'mm')
            continue
        y = ui.TOP + i * ui.PITCH + 31
        active = i == menu.choice
        fg = NAVY if active else WHITE
        accent = NAVY if active else MINT
        d.rounded_rectangle((12, y - 27, 308, y + 27), 12, MINT if active else '#1d3046')
        if i < 2:
            d.polygon([(30, y - 10), (30, y + 10), (46, y)], accent)
        elif i < 4:
            d.ellipse((25, y - 10, 39, y + 4), outline=accent, width=3)
            d.line([(37, y + 2), (46, y + 11), (49, y + 8)], accent, 3)
        elif i == 4:
            d.ellipse((28, y - 12, 46, y + 6), outline=accent, width=3)
            d.ellipse((35, y - 5, 39, y - 1), accent)
            d.polygon([(30, y + 2), (44, y + 2), (37, y + 13)], accent)
        else:
            for dy, length in ((-7, 21), (0, 21), (7, 14)):
                d.line((27, y + dy, 27 + length, y + dy), accent, 3)
        label(61, y, title, 18, fg)
        if active:
            d.line([(279, y), (284, y + 5), (294, y - 6)], fg, 3)
    x = 300 if wide else 160
    y = 261 if wide else 500
    if menu.animated:
        d.rectangle(
            (x - 144, y - 48 if not wide else y - 44, x + 143, y - 45 if not wide else y - 41),
            '#374c62',
        )
    for offset, radius in [(-115, 33), (0, 73), (115, 33)]:
        d.rounded_rectangle(
            (x + offset - radius, y - 33, x + offset + radius, y + 33), 13, '#2a4059'
        )
    for cx in (x - 115, x + 115):
        d.rectangle((cx - 10, y - 1, cx + 10, y + 2), WHITE)
    d.rectangle((x + 113, y - 10, x + 116, y + 11), WHITE)
    if menu.animated:
        if menu.paused:
            d.polygon([(x - 52, y - 10), (x - 52, y + 10), (x - 36, y)], MINT)
        else:
            for cx in (x - 52, x - 42):
                d.rectangle((cx, y - 9, cx + 4, y + 9), MINT)
        label(x + 13, y, f'{ui.SPEEDS[menu.speed]} FPS', 19, WHITE, 'mm')
    else:
        label(x, y, ui.SIZES[menu.size], 19, WHITE, 'mm')
    if not wide:
        label(160, 569, 'PUBLIC DEMO   /   NEVER FUND', 15, '#ffd18b', 'mm')
    if menu.rotation:
        im = im.rotate(-90 * menu.rotation, expand=True)
    return im.tobytes('raw', 'BGRA')


def panels(archive, menu):
    for menu.rotation in range(4):
        archive.writestr(menu.panel(), panel(menu))


def grid(data):
    qr = segno.make_qr(data, error='l', boost_error=False)
    return [''.join(str(int(b)) for b in row) for row in qr.matrix_iter(border=4)]


def samples():
    yield [part.splitlines() for part in bench_fixtures.grids('ur-psbt', 30)]
    yield [
        grid(part)
        for part in qr_screen.ur_parts('crypto-psbt', PSBT(demo.psbt()).to_cbor(), 30, extra=12)
    ]
    yield [grid(demo.seedqr())]
    words = bip39.mnemonic_from_bytes(bytes(32)).split()
    yield [grid(''.join('%04d' % WORDLIST.index(word) for word in words))]
    yield [grid(demo.address())]
    yield [next(bench_fixtures.grids('text', 30)).splitlines()]


def main():
    OUT.mkdir(exist_ok=True, parents=True)
    menu = ui.Menu()
    with ZipFile(OUT / 'public.zip', 'w', compression=ZIP_DEFLATED, compresslevel=3) as archive:
        for i, grids in enumerate(samples()):
            menu.choice = i
            print(ui.CHOICES[i], len(grids), 'frames', len(grids[0]), 'modules with border')
            if not 1 <= len(grids) <= 32:
                raise ValueError('Invalid sequence length')
            if menu.animated:
                for j, rows in enumerate(grids):
                    archive.writestr(
                        f'q{i}-{j:02}', bench_fb.render(rows, ui.W - ui.RAIL, ui.H, 11, 32)
                    )
                for menu.speed in range(len(ui.SPEEDS)):
                    for menu.paused in (False, True):
                        panels(archive, menu)
            else:
                rows = grids[0]
                for menu.size, target in enumerate((325, 420, 530)):
                    scale = min(16, target // len(rows))
                    archive.writestr(
                        f'q{i}-{menu.size}-00',
                        bench_fb.render(rows, ui.W - ui.RAIL, ui.H, scale, 15),
                    )
                    panels(archive, menu)
    with ZipFile(OUT / 'public.zip') as archive:
        raw = ui.compose(archive.read('q0-00'), archive.read(ui.Menu().panel()))
        Image.frombytes('RGB', (ui.W, ui.H), bytes(raw), 'raw', 'BGRX').save(OUT / 'preview.png')


if __name__ == '__main__':
    main()
