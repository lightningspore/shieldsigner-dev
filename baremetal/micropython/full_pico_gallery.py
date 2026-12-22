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


font.update(
    {'M': '7f020c027f', 'V': '1f2040201f', 'X': '6314081463', '9': '064949291e', 'N': '7f0408107f'}
)
ink = 0x0863
gold = 0xFF06
ice = 0x57FF
rose = 0xFA6D
white = 0xFFDF


def exchange(op, seq):
    r = machine.reader(op, seq)
    if not isinstance(r, bytes):
        raise OSError('UART failure', r)
    # Ignore leading slot-change notifications or stale NAKs only before sync.
    start = r.find(b'\x03\x06')
    if start < 0:
        raise OSError('Missing ACK', len(r))
    r = r[start:]
    if len(r) < 13 or r[4:7] != bytes(3) or len(r) != 13 + r[3]:
        raise ValueError('CCID length')
    check = 0
    for v in r:
        check ^= v
    if check or r[7] or r[8] != seq or r[2] != {0x65: 129, 0x63: 129, 0x161: 130}.get(op, 128):
        raise ValueError('CCID framing, slot, sequence or checksum')
    if r[9] & 0xFC:
        raise OSError('CCID status/error', r[9], r[10])
    return r[9], r[12:-1]


def status(message, color):
    display.fill(ink)
    label(160, 78, 'CARD CINEMA', 3, ice, ink)
    label(160, 134, message, 2, color, ink)


def packet(op, seq):
    state, block = exchange(op, seq)
    lrc = 0
    for value in block:
        lrc ^= value
    if state or len(block) < 4 or lrc or block[0] or len(block) != block[2] + 4:
        raise ValueError('T1 framing')
    return block


def read_image(movie=False):
    for i in range(5):
        try:
            state, _ = exchange(101, i + 1)
            break
        except (OSError, ValueError):
            time.sleep_ms(250)
    else:
        raise OSError('No reader')
    if state != 1:
        raise ValueError('Check slot')
    state, atr = exchange(98, 6)
    if state or atr != bytes(
        [
            59,
            220,
            24,
            255,
            129,
            145,
            254,
            31,
            195,
            128,
            115,
            200,
            33,
            19,
            102,
            5,
            3,
            99,
            81,
            0,
            2,
            80,
        ]
    ):
        raise ValueError('Check card')
    state, p = exchange(353, 7)
    if state or p != bytes([24, 16, 255, 77, 0, 254, 0]):
        raise ValueError('T1 parameters')
    if packet(0x300, 8) != bytes([0, 225, 1, 96, 128]):
        raise ValueError('IFSD')
    if packet(0x302 if movie else 0x301, 9)[1:-1] != bytes([0, 2, 144, 0]):
        raise ValueError('Gallery not installed')
    data = []
    blocks = 300 if movie else 121
    for i in range(blocks):
        r = packet(0x400 + i, (10 + i) % 256)
        if r[1] != (0 if i % 2 else 64) or r[2] != 82 or r[-3:-1] != bytes([144, 0]):
            raise ValueError('Image block', i)
        data.append(r[3:-3])
        if i % (12 if movie else 5) == 0:
            rect(35 + i * 250 // blocks, 164, 10, 5, ice)
    return b''.join(data)


def show(data):
    a = b = 0
    for value in data[48:]:
        a = (a + value) % 255
        b = (b + a) % 255
    if data[:4] != b'SSP1' or data[4] != a or data[5] != b:
        raise ValueError('Image checksum')
    colors = [bytes(data[i : i + 2]) * 2 for i in range(48, 80, 2)]
    pairs = [left + right for left in colors for right in colors]
    for y in range(120):
        start = 80 + 80 * y
        row = b''.join([pairs[x] for x in data[start : start + 80]])
        display.blit(0, 2 * y, 320, 2, row * 2)
    print('@@IMAGE', a, b)


# Presence is forced on this prototype. A timed-out read can finish late and
# obscure the PowerOff ACK. Always ask for fresh status, even if the ACK fails.
blocked = False


def power_down():
    for attempt in range(3):
        seq = 140 + 2 * attempt
        if attempt:
            time.sleep_ms(250)
        try:
            exchange(99, seq)
        except (OSError, ValueError) as exc:
            print('@@OFF_REPLY', attempt, exc)
        try:
            if exchange(101, seq + 1)[0] in (1, 2):
                print('@@SLOT_OFF')
                return True
        except (OSError, ValueError) as exc:
            print('@@STATUS_REPLY', attempt, exc)
    return False


def play(data):
    if len(data) != 24000 or data[:4] != b'FLM1' or data[5:7] != bytes([144, 12]):
        raise ValueError('Movie format')
    a = b = 0
    for i in range(4, len(data)):
        a = (a + (0 if i in (8, 9) else data[i])) % 255
        b = (b + a) % 255
    if data[8] != a or data[9] != b:
        raise ValueError('Movie checksum')
    frame = 0
    prev = display.buttons()
    paused = False
    started = time.ticks_ms()
    first = True
    while True:
        now = time.ticks_ms()
        keys = display.buttons()
        if keys and not prev:
            if keys == 16:
                return
            if keys == 32:
                paused = not paused
        prev = keys
        if not paused:
            display.movie_frame(data, frame)
            frame = (frame + 1) % 144
            if first and frame == 1:
                print('@@MOVIE', a, b)
        delay = 83 - ((time.ticks_ms() - now) & 0x3FFFFFFF)
        if delay > 0:
            time.sleep_ms(delay)
        if first and frame == 0 and not paused:
            print('@@LOOP_MS', ((time.ticks_ms() - started) & 0x3FFFFFFF))
            first = False


def load(movie=False):
    global blocked
    if blocked:
        # Only retry deactivation. A new press is required to energize a card.
        status('CHECKING POWER', gold)
        blocked = not power_down()
        if blocked:
            status('POWER UNKNOWN  OK RETRY', rose)
        else:
            status('SLOT OFF   PRESS OK', ice)
        return
    status('READING   KEEP CARD IN', gold)
    data = None
    blocked = True
    try:
        data = read_image(movie)
    except (OSError, ValueError) as exc:
        print('@@READ_ERROR', exc)
    finally:
        blocked = not power_down()
    if blocked:
        status('POWER UNKNOWN  OK RETRY', rose)
        return
    if data:
        try:
            if movie:
                play(data)
                status('INSERT CARD   PRESS OK', gold)
            else:
                show(data)
            return
        except ValueError as exc:
            print('@@IMAGE_ERROR', exc)
    status('CHECK CARD   PRESS OK', rose)


def run(movie=False, autoplay=False):
    status('INSERT CARD   PRESS OK', gold)
    print('@@GALLERY_READY')
    while True:
        if autoplay or display.buttons() == 16:
            time.sleep_ms(25)
            if autoplay or display.buttons() == 16:
                autoplay = False
                try:
                    load(movie)
                except Exception as exc:  # noqa: BLE001
                    # Preserve the UI even for unexpected port/driver exceptions.
                    # A failed cleanup leaves the power-only retry interlock set.
                    print('@@VIEWER_ERROR', exc)
                    if blocked:
                        status('POWER UNKNOWN  OK RETRY', rose)
                    else:
                        status('READ ERROR   PRESS OK', rose)
                while display.buttons():
                    time.sleep_ms(20)
        time.sleep_ms(25)


if __name__ == '__main__':
    run(True)
