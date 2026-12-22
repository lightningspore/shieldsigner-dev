# SEC1210/PV-UR2 SC1 transport test. Class B (3 V). No APDU or PIN commands.
import time

import machine


def exchange(op, seq):
    start_ms = time.ticks_ms()
    r = machine.reader(op, seq)
    elapsed = time.ticks_ms() - start_ms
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
    if check or r[7] or r[8] != seq or r[2] != (128 if op == 98 else 129):
        raise ValueError('CCID framing, slot, sequence or checksum')
    print('@@CCID op/status/error/ms incl 100ms idle', op, r[9], r[10], elapsed)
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
for seq in range(3, 103):
    try:
        state, payload = exchange(0x65, seq)
    except (OSError, ValueError) as exc:
        if seq > 5:
            raise
        print('@@RETRY', exc)
        time.sleep_ms(350)
        continue
    if state == 1:
        print('@@SC1 presence asserted, inactive')
        break
    if state != 2:
        raise ValueError('Unexpected initial slot state', state)
    time.sleep_ms(600)
else:
    raise OSError('No card detected')
try:
    active, atr = exchange(0x62, 110)
    if active != 0:
        raise ValueError('Activation failed', active)
    atr_check(atr)
    print('@@ATR valid, bytes', len(atr))
finally:
    try:
        off, _ = exchange(0x63, 111)
        print('@@SC1 after power off', off)
        assert off in (1, 2)
    finally:
        final, _ = exchange(0x65, 112)
        print('@@FINAL state', final)
        assert final in (1, 2)
print('@@PASS SC1 activation, ATR and power off')
