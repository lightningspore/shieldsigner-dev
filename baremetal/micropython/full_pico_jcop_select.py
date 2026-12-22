# Bench-only SC1 test for the observed JCOP3 ATR. SELECT and GET DATA only.
# No authentication, installation or persistent writes. Run with card seated.
import time

import machine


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


def atr_check(data):
    if not 2 <= len(data) <= 33 or data[0] not in (0x3B, 0x3F):
        raise ValueError('ATR convention or size')
    flags = data[1] >> 4
    pos = 2
    tck = False
    while flags:
        for bit in (1, 2, 4):
            if flags & bit:
                pos += 1
        if not flags & 8:
            break
        td = data[pos]
        pos += 1
        tck = tck or bool(td & 15)
        flags = td >> 4
    if pos + (data[1] & 15) + int(tck) != len(data):
        raise ValueError('ATR format')
    if tck:
        checksum = 0
        for v in data[1:]:
            checksum ^= v
        if checksum:
            raise ValueError('ATR checksum')


assert machine.console_status()['usb_only']
for seq in range(1, 6):
    try:
        state, _ = exchange(0x65, seq)
        print('@@SC1 initial', state)
        break
    except (OSError, ValueError) as exc:
        print('@@UART retry', exc)
        time.sleep_ms(400)
else:
    raise OSError('Reader not responding')
try:
    active, atr = exchange(0x62, 110)
    print('@@SC1 activation status', active, 'bytes', len(atr))
    if active == 0:
        atr_check(atr)
        if atr != bytes(
            [
                0x3B,
                0xDC,
                0x18,
                0xFF,
                0x81,
                0x91,
                0xFE,
                0x1F,
                0xC3,
                0x80,
                0x73,
                0xC8,
                0x21,
                0x13,
                0x66,
                0x05,
                0x03,
                0x63,
                0x51,
                0,
                2,
                0x50,
            ]
        ):
            raise ValueError('Unexpected ATR')
        st, params = exchange(0x161, 113)
        print('@@params', st, list(params))
        if st or len(params) != 7 or params[1] & 1:
            raise ValueError('Expected T1 LRC')
        st, reply = exchange(0x16F, 114)
        lrc = 0
        for v in reply:
            lrc ^= v
        if st or lrc or len(reply) < 6 or reply[:2] != bytes(2) or len(reply) != 4 + reply[2]:
            raise ValueError('T1 response')
        if reply[3:15] != bytes([0x6F, 16, 0x84, 8, 0xA0, 0, 0, 1, 0x51, 0, 0, 0]) or reply[
            -3:-1
        ] != bytes([144, 0]):
            raise ValueError('Card manager SELECT failed')
        print('@@SELECT 9000')
        expected = 64
        seq = 115
        for op, tag in ((0x1E0, 224), (0x166, 102)):
            data = b''
            for part in range(10):
                st, block = exchange(op, seq)
                seq += 1
                lrc = 0
                for value in block:
                    lrc ^= value
                if (
                    st
                    or lrc
                    or len(block) < 4
                    or block[0]
                    or block[1] not in (expected, expected | 32)
                    or len(block) != 4 + block[2]
                ):
                    raise ValueError('Bad T1 response')
                data += block[3:-1]
                expected ^= 64
                if not block[1] & 32:
                    break
                op = 0x190 if expected else 0x180
            else:
                raise ValueError('T1 chain too long')
            if len(data) < 2:
                raise ValueError('Missing status')
            print('@@GET', tag, 'status', list(data[-2:]))
            if data[-2:] == bytes([144, 0]) and data[0] == tag:
                print('@@metadata', ' '.join(['%02X' % b for b in data[:-2]]))  # noqa: UP031
except (OSError, ValueError, IndexError) as exc:
    print('@@DIAGNOSTIC failed', exc)
finally:
    try:
        print('@@POWER OFF', exchange(0x63, 111)[0])
    except (OSError, ValueError) as exc:
        print('@@POWER OFF reply', exc)
    state, _ = exchange(0x65, 112)
    print('@@FINAL state', state)
    assert state in (1, 2)
