# Bench-only SC1 test for the observed JCOP3 ATR. Read the Pocket Dungeon checkpoint.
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
        st, reply = exchange(0x201, 114)
        lrc = 0
        for v in reply:
            lrc ^= v
        if st or lrc or len(reply) < 6 or reply[:2] != bytes(2) or len(reply) != 4 + reply[2]:
            raise ValueError('Invalid T1 response')
        if reply[3:-1] != bytes([144, 0]):
            raise ValueError('Applet not selected')
        print('@@SELECT F0535344470101 9000')
        st, reply = exchange(0x204, 115)
        lrc = 0
        for b in reply:
            lrc ^= b
        if (
            st
            or lrc
            or len(reply) != 9
            or reply[:3] != bytes([0, 64, 5])
            or reply[-3:-1] != bytes([144, 0])
        ):
            raise ValueError('No valid checkpoint')
        print('@@CHECKPOINT', list(reply[3:6]))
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
