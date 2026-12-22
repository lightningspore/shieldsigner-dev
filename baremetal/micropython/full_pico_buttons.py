# Full-size Pico J701. Use the full-pico-lcd RAM image.
import display, machine, time

assert machine.console_status()['usb_only']
display.init('full-pico320')
assert display.status()['gpio_ddr_high'] == 24
assert display.status()['gpio_ddr_low'] == 0
font = dict(
    zip(
        ' ABCDEFGHIKLNOPRSTUWY123456780/',
        (
            '00000',
            '7e1111117e',
            '7f49494936',
            '3e41414122',
            '7f4141221c',
            '7f49494941',
            '7f09090901',
            '3e4149497a',
            '7f0808087f',
            '00417f4100',
            '7f08142241',
            '7f40404040',
            '7f0204087f',
            '3e4141413e',
            '7f09090906',
            '7f09192946',
            '2649494932',
            '01017f0101',
            '3f4040403f',
            '3f4038403f',
            '0708700807',
            '00427f4000',
            '4261514946',
            '2141454b31',
            '1814127f10',
            '2745454539',
            '3c4a494930',
            '0171090503',
            '3649494936',
            '3e5149453e',
            '2010080402',
        ),
    )
)
font[' '] = '0000000000'


def rgb(c):
    return bytes([c >> 8, c & 255])


def rect(x, y, w, h, c):
    row = rgb(c) * w
    for j in range(0, h, 8):
        n = min(h - j, 8)
        display.blit(x, y + j, w, n, row * n)


def label(cx, y, s, scale, fg, bg):
    cols = []
    for letter in s:
        code = font[letter]
        cols.extend([int(code[i : i + 2], 16) for i in range(0, 10, 2)])
        cols.append(0)
    palette = (rgb(bg) * scale, rgb(fg) * scale)
    for j in range(7):
        line = b''.join([palette[(v >> j) & 1] for v in cols])
        display.blit(cx - len(line) // 4, y + j * scale, len(line) // 2, scale, line * scale)


navy = 0x0863
lime = 0xBFC6
white = 0xFFFF
blue = 0x1A0A
cyan = 0x3EFF


# Split lightning shield from assets/branding/shieldsigner-mark.svg.
def victory():
    import gc

    gc.collect()
    display.fill(navy)
    gold = 0xFD80
    colors = (cyan, lime, white, gold)
    # Eight light trails converge on the shield.
    rays = ((0, -96), (89, -75), (140, 0), (89, 75), (0, 96), (-89, 75), (-140, 0), (-89, -75))
    for k in range(26):
        for i, (dx, dy) in enumerate(rays):
            for j, col in ((k - 4, navy), (k - 2, blue), (k, colors[i % 4])):
                if 0 <= j <= 21:
                    rect(158 + dx * (22 - j) // 22, 108 + dy * (22 - j) // 22, 5, 5, col)
        time.sleep_ms(14)
    rect(146, 96, 28, 28, navy)
    # Scan-convert both halves once. A moving highlight follows the reveal.
    shapes = (
        (
            (31, 4),
            (33, 4),
            (42, 9),
            (16, 30),
            (35, 37),
            (19, 56),
            (13, 48),
            (9, 38),
            (7, 27),
            (7, 17),
            (9, 15),
        ),
        (
            (46, 11),
            (55, 15),
            (57, 17),
            (56, 31),
            (53, 41),
            (48, 50),
            (41, 57),
            (32, 64),
            (22, 58),
            (50, 32),
            (32, 25),
        ),
    )
    spans = []
    for y in range(4, 64):
        row = []
        for part, poly in enumerate(shapes):
            edges = []
            a, b = poly[-1]
            for x, z in poly:
                if min(b, z) <= y < max(b, z):
                    edges.append(2 * a + 2 * (x - a) * (y - b) // (z - b))
                a, b = x, z
            edges.sort()
            for i in range(0, len(edges), 2):
                w = edges[i + 1] - edges[i]
                if w:
                    row.append((96 + edges[i], w, cyan if part == 0 else lime))
        spans.append(row)
    for k in range(64):
        for j in (k - 4, k):
            if 0 <= j < 60:
                for x, w, col in spans[j]:
                    rect(x, 37 + j * 2, w, 2, white if j == k else col)
        time.sleep_ms(7)
    label(160, 174, 'SHIELDSIGNER', 3, white, navy)
    label(160, 209, '8/8  ALL KEYS PASS', 2, lime, navy)
    for i in range(8):
        rect(96 + i * 16, 17, 12, 4, colors[i % 4])
        time.sleep_ms(48)
    for cx, cy in ((51, 96), (266, 62), (260, 126), (58, 50)):
        for k in range(17):
            for i, (dx, dy) in enumerate(rays):
                for j in (k - 3, k):
                    if 0 <= j < 14:
                        r = 3 + j * (28 - j) // 6
                        rect(
                            cx + dx * r // 140,
                            cy + dy * r // 96 + j * j // 15,
                            3,
                            3,
                            navy if j != k else colors[i % 4],
                        )
            time.sleep_ms(16)
    print('@@VICTORY complete')


tiles = (
    (86, 53, 'UP'),
    (86, 155, 'DOWN'),
    (13, 104, 'LEFT'),
    (159, 104, 'RIGHT'),
    (86, 104, 'OK'),
    (239, 53, 'KEY1'),
    (239, 104, 'KEY2'),
    (239, 155, 'KEY3'),
)
display.fill(navy)
label(123, 15, 'SHIELDSIGNER', 3, white, navy)
rect(13, 43, 294, 2, cyan)


def tile(i, active, done):
    x, y, name = tiles[i]
    bg = cyan if active else lime if done else blue
    rect(x, y, 68, 43, bg)
    label(x + 34, y + 15, name, 2, navy if active or done else white, bg)


def score(done):
    n = bin(done).count('1')
    label(275, 19, str(n) + '/8', 2, lime, navy)
    if n == 8:
        rect(0, 205, 320, 35, lime)
        label(160, 216, 'ALL KEYS PASS', 2, navy, lime)


label(160, 216, 'PRESS AND RELEASE', 2, white, navy)
for i in range(8):
    tile(i, False, False)
score(0)
print('@@KEYS_READY', display.buttons())
prev = display.buttons()
armed = done = 0
while True:
    time.sleep_ms(12)
    mask = display.buttons()
    if mask == prev:
        continue
    time.sleep_ms(18)
    if display.buttons() != mask:
        continue
    if mask and mask & (mask - 1) == 0 and prev == 0:
        armed = mask
    elif mask == 0:
        done |= armed
        armed = 0
    else:
        armed = 0
    for i in range(8):
        bit = 1 << i
        if (prev ^ mask) & bit:
            tile(i, mask & bit, done & bit)
    prev = mask
    score(done)
    print('@@KEY', mask, done)
    if done == 255 and not mask:
        time.sleep_ms(350)
        victory()
        print('@@PASS all eight press-release cycles')
        break
