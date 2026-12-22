# Full-size Pico J701. Use the full-pico-lcd RAM image.
import time

import display
import machine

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


# Pocket Dungeon. Volatile game state only. No smart card commands.
font.update(
    {'M': '7f020c027f', 'V': '1f2040201f', 'X': '6314081463', '9': '064949291e', 'N': '7f0408107f'}
)
ink = 0x0863
gold = 0xFF06
ice = 0x57FF
rose = 0xFA6D
white = 0xFFDF
# 10x10 two-pixel sprites. Alternate palettes for each depth.
art = {
    '#': '2222222222 1111011111 1111011111 1000000000 2212222222 1101111111 1101111111 0000000000 1111110111 0000000000',
    '@': '0000444000 0000440000 0033333300 0322222230 0320000030 0320505030 0022222200 0443333440 0422222240 0022002200',
    'b': '0000000000 8000000008 8808008088 8888888888 0883883880 0084884800 0008888000 0008008000 0000000000 0000000000',
    'k': '0000000000 0000066600 0000677760 0000670760 0000677760 0006766600 0066700000 0676600000 0660000000 0000000000',
    'd': '0002222000 0026666200 0261111620 0211111120 0211661120 0211661120 0211611120 0211111120 0222222220 0333333330',
    'h': '0000000000 0044004400 0494444440 0494444440 0444444440 0044444400 0004444000 0000440000 0000000000 0000000000',
    '*': '0000000000 0000550000 0005995000 0059999500 0599999950 0059999500 0005995000 0000550000 0000000000 0000000000',
    '.': '0000000000 0000000000 0000000000 0000000000 0000000000 0000000000 0010000000 0000000000 0000000000 0000000000',
}
levels = (
    (
        '###############',
        '#@...#..*....d#',
        '#.##.#.###.##.#',
        '#..*.#..b...#.#',
        '###.###.###.#.#',
        '#h..b...#...#.#',
        '#.#####.#.###.#',
        '#...*...#..b.k#',
        '###############',
    ),
    (
        '###############',
        '#d..#...b..#.k#',
        '###.#.####.#..#',
        '#*..#..*.#...b#',
        '#.####.#.###.##',
        '#..b...#...#.*#',
        '#.####.###.##.#',
        '#h...b..@.....#',
        '###############',
    ),
    (
        '###############',
        '#k.b..#d#...b*#',
        '#.###.#.#.###.#',
        '#...#..b..#...#',
        '###.###.###.###',
        '#*..b..@..b..*#',
        '#.###.###.###.#',
        '#...h..b......#',
        '###############',
    ),
)


def sprites(depth):
    wall, light = ((0x21AA, 0x5391), (0x412C, 0x99FD), (0x1988, 0x3691))[depth]
    colors = [
        rgb(c) * 2 for c in (ink, wall, light, white, rose, ice, gold, 0xFFFA, 0xCA5F, 0xAFFF)
    ]
    return {
        k: b''.join([b''.join([colors[int(p)] for p in line]) * 2 for line in v.split()])
        for k, v in art.items()
    }


def tile(i, ch):
    display.blit(10 + i % 15 * 20, 30 + i // 15 * 20, 20, 20, pics[ch])


def paint():
    for i, c in enumerate(board):
        v = '@' if i == hero else 'b' if i in bats else c
        if cache[i] != v:
            tile(i, v)
            cache[i] = v


def note(s, c=ice):
    rect(0, 213, 320, 27, ink)
    label(160, 219, s, 2, c, ink)


def hud():
    rect(0, 0, 320, 29, ink)
    label(66, 8, 'DEPTH ' + str(depth + 1) + '/3', 2, white, ink)
    for n in range(5):
        rect(134 + n * 14, 9, 10, 12, rose if n < hp else 0x31A8)
    label(230, 8, 'KEY', 2, gold if key else 0x5391, ink)
    label(283, 8, str(gems) + '/9', 2, ice, ink)


def enter(n):
    global depth, board, bats, hero, key, pics, cache, turn
    depth = n
    pics = sprites(n)
    board = list(''.join(levels[n]))
    bats = []
    for i, c in enumerate(board):
        if c == '@':
            hero = i
        if c == 'b':
            bats.append(i)
        if c in '@b':
            board[i] = '.'
    key = False
    turn = 0
    cache = [''] * 135
    hud()
    paint()
    note('FIND KEY   OK TO SLASH')


def reset():
    global hp, gems, ended
    hp = 5
    gems = 0
    ended = False
    display.fill(ink)
    enter(0)


def distance(a, b):
    return abs(a % 15 - b % 15) + abs(a // 15 - b // 15)


def finish(win):
    global ended
    ended = True
    c = gold if win else rose
    rect(36, 68, 248, 100, c)
    rect(39, 71, 242, 94, ink)
    label(160, 84, 'YOU ESCAPED' if win else 'FALLEN', 3, c, ink)
    label(160, 123, 'GEMS ' + str(gems) + '/9', 2, ice, ink)
    note('OK TO PLAY AGAIN')


moves = {1: -15, 2: 15, 4: -1, 8: 1}


def act(button):
    global hero, hp, gems, key, turn
    if ended:
        if button == 16:
            reset()
        return
    msg = 'REACH DOOR' if key else 'FIND KEY   OK TO SLASH'
    if button == 16:
        for d in moves.values():
            i = hero + d
            if board[i] != '#':
                tile(i, '*')
                cache[i] = ''
                if i in bats:
                    bats.remove(i)
                    msg = 'BAT DOWN'
        time.sleep_ms(85)
    elif button in moves:
        i = hero + moves[button]
        c = board[i]
        if c == '#':
            return
        if i in bats:
            note('OK TO SLASH', gold)
            return
        if c == 'd':
            if not key:
                note('LOCKED   FIND THE KEY', gold)
            elif depth == 2:
                finish(True)
            else:
                hp = min(5, hp + 1)
                enter(depth + 1)
            return
        if c == 'k':
            key = True
            msg = 'KEY FOUND   REACH DOOR'
        elif c == 'h':
            hp = min(5, hp + 2)
            msg = 'HEALED'
        elif c == '*':
            gems += 1
            msg = 'GEM FOUND'
        board[i] = '.'
        hero = i
    else:
        return
    turn += 1
    for j, b in enumerate(bats):
        dist = distance(hero, b)
        if dist == 1 and turn % 2 == 0:
            hp -= 1
            msg = 'HIT   OK TO SLASH'
        elif dist <= 5 and turn % 2 == 0:
            for d in moves.values():
                i = b + d
                if board[i] == '.' and i not in bats and distance(hero, i) < dist:
                    bats[j] = i
                    break
    hp = max(0, hp)
    paint()
    hud()
    note(msg)
    if not hp:
        finish(False)


reset()
note('POCKET DUNGEON', gold)
print('@@DUNGEON_READY')
prev = display.buttons()
while True:
    time.sleep_ms(12)
    mask = display.buttons()
    if mask != prev:
        time.sleep_ms(16)
        if display.buttons() == mask:
            if not prev and mask:
                act(mask)
            prev = mask
