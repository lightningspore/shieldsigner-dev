"""Build two original, self-contained indexed sprite movies and GIF previews."""

import random
from math import cos, pi, sin
from pathlib import Path

from PIL import Image, ImageDraw

out = Path(__file__).resolve().parents[2] / 'dist/movie-card'
out.mkdir(exist_ok=True, parents=True)
W, H = 160, 120
N = 144


def pack(im):
    raw = im.tobytes()
    return bytes((a << 4) | b for a, b in zip(raw[::2], raw[1::2], strict=True))


def sprite(w, h):
    im = Image.new('P', (w, h))
    sprites.append(im)
    return ImageDraw.Draw(im)


def start(hexes):
    global sprites, bg, d, pal, rng
    rng = random.Random(330)
    pal = bytes.fromhex(hexes)
    assert len(pal) == 48
    sprites = []
    bg = Image.new('P', (W, H))
    d = ImageDraw.Draw(bg)


def finish(name, frame):
    data = bytearray(48)
    data[:8] = b'FLM1' + bytes([len(sprites), N, 12, 0])
    for i in range(0, 48, 3):
        r, g, b = pal[i : i + 3]
        data.extend(((r >> 3) << 11 | (g >> 2) << 5 | (b >> 3)).to_bytes(2, 'big'))
    data.extend(pack(bg))
    for im in sprites:
        data.extend(im.size)
        data.extend(pack(im))
    frames = []
    for n in range(N):
        scene = bg.copy()
        items = frame(n, 2 * pi * n / N)
        data.append(len(items))
        for idx, x, y in items:
            x, y = round(x), round(y)
            im = sprites[idx]
            data.extend([idx, x + 64, y + 64])
            scene.paste(im, (x, y), im.point([0] + [255] * 255, 'L'))
        scene.putpalette(pal)
        frames.append(scene)
    print(name, len(data), len(sprites))
    assert len(data) <= 24000
    data.extend(bytes(24000 - len(data)))
    a = b = 0
    for v in data[4:]:
        a = (a + v) % 255
        b = (b + a) % 255
    data[8:10] = bytes([a, b])
    (out / (name + '.bin')).write_bytes(data)
    frames[0].save(
        out / (name + '.gif'),
        save_all=True,
        append_images=frames[1:],
        duration=[80, 80, 90] * 48,
        loop=0,
        optimize=False,
    )


def ocean():
    start(
        '021025 061a37 092955 084675 07638c 0788a1 13b7be 63ead6 defce5 ffda64 ff8a31 dc424f 782c67 b568bc 24a994 156077'
    )
    for y in range(120):
        d.line((0, y, 159, y), max(1, 6 - y // 17))
    for x in [18, 31, 80, 84, 115, 147]:
        for y in range(55):
            a = x - y // 2
            d.line((a, y, a + int(3 + y * 0.19), y), min(7, 7 - y // 17))
    for _ in range(140):
        x, y = rng.randrange(160), rng.randrange(7)
        d.line((x, y, x + rng.randrange(2, 13), y), rng.choice([5, 7, 8]))
    for _ in range(90):
        x, y = rng.randrange(160), rng.randrange(9, 95)
        d.point((x, y), rng.choice([4, 5, 6]))
    for j in range(3):
        for x in range(160):
            y = int(81 + j * 15 + 6 * sin(x * 0.1 + j) + 4 * sin(x * 0.23) + rng.random() * 3)
            d.line((x, y, x, 119), [2, 1, 0][j])
    for x, y in [(7, 104), (22, 111), (139, 107), (153, 102), (105, 118), (48, 119)]:
        for k in range(7):
            h = rng.randrange(8, 37)
            pts = [(x + int((k - 3) * t / 6 + 2 * sin(t * 0.32 + k)), y - t) for t in range(h)]
            d.line(pts, rng.choice([14, 15, 3]), 2)
    for x, y in [(32, 113), (132, 112), (4, 115), (115, 121), (63, 121)]:
        for j in range(8):
            a = x + rng.randrange(-10, 11)
            b = y - rng.randrange(5, 21)
            d.line([(x, y), (x, b + 9), (a, b + 5), (a, b)], 12, 3)
            d.line((a, b, a, b + 4), 11, 2)
            d.point((a, b), 10)
    for x in range(0, 160, 4):
        d.ellipse((x - 4, 116 + rng.randrange(-3, 4), x + 6, 126), 1)
    # A brass research sub with a revolving propeller and domed cockpit.
    for j in range(4):
        s = sprite(38, 24)
        s.rectangle((10, 3, 19, 8), 10)
        s.line([(14, 4), (14, 1), (18, 1)], 9, 2)
        s.rectangle((4, 11, 10, 14), 12)
        s.ellipse((2, 11 - [5, 2, 0, 3][j], 4, 14 + [5, 2, 0, 3][j]), 7)
        s.ellipse((6, 5, 35, 21), 1)
        s.ellipse((7, 5, 34, 19), 10)
        s.ellipse((8, 5, 33, 16), 9)
        s.ellipse((19, 5, 33, 18), 1)
        s.ellipse((21, 6, 32, 16), 5)
        s.ellipse((22, 6, 31, 14), 6)
        s.line((23, 9, 26, 7), 8, 2)
        s.rectangle((12, 11, 16, 14), 2)
        s.line((12, 11, 16, 11), 8)
        s.polygon([(16, 15), (9, 20), (18, 19), (21, 15)], 11)
        s.rectangle((33, 13, 36, 15), 8)
    for j in range(3):
        s = sprite(14, 8)
        s.polygon([(13, 1 + j), (9, 4), (13, 7 - j)], 10)
        s.ellipse((1, 1, 10, 6), 11)
        s.ellipse((1, 1, 9, 4), 10)
        s.rectangle((5, 1, 6, 5), 8)
        s.point((2, 3), 1)
    for j in range(4):
        s = sprite(20, 24)
        for k in range(4):
            s.line(
                [
                    (5 + 3 * k + int(1.7 * sin(i * 0.55 + j * 1.57)), 9 + i)
                    for i in range(11 + k % 2 * 3)
                ],
                13,
            )
        s.ellipse((2 + j % 2, j % 2, 17 - j % 2, 15), 12)
        s.rectangle((0, 12, 19, 15), 0)
        s.ellipse((3, j % 2, 16, 10), 13)
        s.line((5, 5, 8, 2), 8, 2)
        s.line((4, 11, 16, 11), 7)
    s = sprite(6, 6)
    s.ellipse((0, 0, 4, 4), outline=7)
    s.point((1, 1), 8)
    for j in range(4):
        s = sprite(46, 32)
        s.polygon([(3, 12), (21, 7), (31, 9), (37, 14), (28, 21), (9, 20)], 15)
        s.ellipse((5, 4, 32, 19), 14)
        s.ellipse((8, 4, 29, 14), 15)
        for x in (11, 18, 25):
            s.polygon([(x, 6), (x + 3, 9), (x, 12), (x - 3, 9)], 14)
        s.ellipse((30, 9, 43, 17), 7)
        s.ellipse((38, 10, 40, 13), 1)
        s.line((40, 15, 43, 14), 15)
        v = [3, 11, 15, 8][j]
        s.polygon([(19, 15), (28, 14), (30, 16 + v), (25, 15 + v), (22, 18)], 6)
        s.polygon([(10, 15), (3, 21), (12, 19)], 7)

    def frame(n, t):
        items = []
        for k in range(5):
            items.append(
                (
                    4 + (n // 2 + k) % 3,
                    174 - (n * 1.5 + k * 18) % 216,
                    24 + k * 5 + 3 * sin(4 * t + k),
                )
            )
        for k in range(3):
            items.append(
                (7 + (n // 4 + k) % 4, 14 + 59 * k + 4 * sin(t + k), 119 - (n + k * 49) % 144)
            )
        x = -40 + 202 * n / N
        y = 51 + 13 * sin(2 * t)
        for k in range(4):
            u = (n + 6 * k) % 24
            items.append((11, max(-60, x - 1 - u * 0.8), y + 9 - 1.6 * u + sin(u)))
        items.append((n % 4, x, y))
        items.append((12 + (n // 5) % 4, -48 + 211 * ((n + 67) % N) / N, 72 + 10 * sin(2 * t + 1)))
        return items

    finish('ocean', frame)


def space():
    start(
        '060824 111139 22205a 493384 9355b3 e28ac2 ffd4ac fffad6 ff9958 e64a58 871f5b 4585be 51dcee cbfaff 60598f 262048'
    )
    for y in range(120):
        d.line((0, y, 159, y), 0 if y < 32 else 1 if y < 84 else 2)
    for i in range(140):
        x = rng.randrange(160)
        y = int(94 - x * 0.47 + rng.gauss(0, 9))
        r = rng.randrange(2, 12)
        d.ellipse((x - r, y - r, x + r, y + r), rng.choice([2, 3, 2, 1]))
    for _ in range(260):
        d.point((rng.randrange(160), rng.randrange(120)), rng.choice([3, 4, 6, 7, 12, 14]))
    for x, y in [(14, 17), (64, 14), (78, 91), (146, 12), (33, 63), (122, 76)]:
        d.line((x - 2, y, x + 2, y), 12)
        d.line((x, y - 2, x, y + 2), 13)
    for y in range(120):
        for x in range(160):
            u, v = x - 109, y - 42
            r = (u * u + v * v) ** 0.5
            a = v + u * 0.28
            ring = (u * u + (a * 4) ** 2) ** 0.5
            if r < 30:
                col = [6, 8, 8, 9, 8, 9, 5, 9, 10, 9, 10, 4][
                    int((a + 32 + u * u * 0.003) / 5.9) % 12
                ]
                if u - v * 0.3 > 12 + cos(v / 16) * 5:
                    col = 10 if a < 1 else 3
                if r > 28 and u < 0:
                    col = 7
                d.point((x, y), col)
            if (a > 0 or r >= 30) and 35 < ring < 52:
                d.point((x, y), [5, 6, 7, 6, 4, 4, 2, 5, 6][int((ring - 35) / 2)])
    for x in range(160):
        y = int(102 + 8 * sin(x * 0.03) - 0.00065 * (x - 80) ** 2)
        for j, c in enumerate((13, 12, 11, 2, 1)):
            d.line((x, y + j * 2, x, 119), c)
    for j in range(4):
        s = sprite(48, 24)
        s.polygon([(15, 9), (9, 1), (17, 3), (28, 10)], 9)
        s.polygon([(11, 9), (25, 5), (34, 5), (46, 12), (32, 17), (12, 16)], 11)
        s.polygon([(11, 9), (25, 5), (34, 5), (46, 12), (12, 12)], 13)
        s.polygon([(23, 9), (27, 4), (33, 4), (39, 9)], 1)
        s.polygon([(26, 8), (28, 5), (33, 5), (36, 8)], 12)
        s.line((12, 13, 41, 13), 9, 2)
        s.polygon([(17, 14), (7, 23), (20, 21), (31, 14)], 9)
        s.polygon([(17, 14), (13, 19), (20, 18), (27, 14)], 7)
        s.rectangle((10, 9, 14, 15), 3)
        s.polygon([(10, 9), (j, 12), (10, 15)], 12)
        s.line((j + 3, 12, 10, 12), 13, 2)
    s = sprite(20, 18)
    s.polygon([(0, 8), (6, 1), (14, 0), (19, 6), (16, 15), (5, 17)], 15)
    s.polygon([(0, 8), (6, 1), (14, 0), (17, 4), (11, 9), (6, 15)], 14)
    s.line((1, 7, 7, 1), 6)
    s.ellipse((6, 5, 10, 8), 3)
    s.ellipse((13, 11, 15, 13), 3)
    s = sprite(34, 10)
    s.polygon([(0, 8), (30, 0), (14, 7)], 11)
    s.line((1, 8, 15, 5), 12, 2)
    s.ellipse((0, 6, 4, 9), 13)
    for i in range(3):
        s = sprite(8, 8)
        s.line((3 - i, 3, 3 + i, 3), 7)
        s.line((3, 2 - i, 3, 4 + i), 13)
    s = sprite(24, 18)
    s.rectangle((1, 6, 22, 7), 7)
    for x in (0, 16):
        s.rectangle((x, 3, x + 7, 11), 11, outline=13)
        s.line((x + 4, 4, x + 4, 10), 1)
    s.rectangle((9, 4, 14, 12), 8)
    s.line((11, 12, 11, 16), 7)
    s.point((11, 17), 9)

    def frame(n, t):
        items = [(9, 158 - 190 * n / N, 22 + 7 * sin(t))]
        for k in range(7):
            items.append(
                (
                    6 + (n // 5 + k) % 3,
                    164 - 176 * ((n * (1 + k % 3) + k * 22) % N) / N,
                    5 + (k * 41) % 95,
                )
            )
        for k in range(3):
            items.append(
                (
                    5,
                    166 - 207 * ((n * 2 + 50 * k) % N) / N,
                    5 + 20 * k + 47 * ((n * 2 + 50 * k) % N) / N,
                )
            )
        items.append(
            (n % 4, round(53 - 39 * cos(t) - 11 * sin(3 * t)), 56 + 22 * sin(2 * t) - 11 * cos(t))
        )
        for k in range(3):
            items.append((4, 168 - 194 * ((3 * n + 48 * k) % N) / N, 80 + 10 * k + 6 * cos(t + k)))
        return items

    finish('space', frame)


if __name__ == '__main__':
    ocean()
    space()
