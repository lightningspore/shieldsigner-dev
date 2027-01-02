# SPDX-License-Identifier: MIT
"""Read-only SC1 sessions on the Full Pico, scoped to the bench JCOP3 profile."""

import hashlib

# Matching an electrical/transport profile does not authenticate the card.
ATR = b'\x3b\xdc\x18\xff\x81\x91\xfe\x1f\xc3\x80\x73\xc8\x21\x13\x66\x05\x03\x63\x51\x00\x02\x50'
PARAMETERS = b'\x18\x10\xff\x4d\x00\xfe\x00'
OK = b'\x90\x00'
MISSING = b'\x6a\x82'
STATUS, OFF, ON, SET_T1, IFSD = 0x65, 0x63, 0x62, 0x161, 0x300
GALLERY, CINEMA = 0x301, 0x302
WALLETS = ('SeedKeeper', 'Satochip')
MAX_WTX = 8
# Only these public, complete demo assets may overwrite the LCD.
MEDIA = {
    CINEMA: (
        300,
        {
            '86aa6774ebd9e6f3b03904a722f957a20d7e8668c0206d5e513b07b291d02abb': 'Ocean',
            '6df694911f5b21f758e281fce71d2e5fa6e89b56e8ae5b959a2b5ebc341016ca': 'Space',
        },
    ),
    GALLERY: (
        121,
        {
            'b15ab15defdb03c101dafe7a2143e58ce36f9ed64657adf64340998924967f58': 'Moon',
            'd7c0a1a4d1e05b36f39eb3ec356d4f5d101f3cb5cce7f39b4de7cc43d4bd2c4f': 'Alpine',
        },
    ),
}


class CardError(Exception):
    """Only fixed messages, never card response bytes."""


class PowerUnknown(Exception):
    """A fresh GetSlotStatus has yet to confirm shutdown."""


def _xor(data):
    result = 0
    for b in data:
        result ^= b
    return result


class Reader:
    def __init__(self, transfer, sleep_ms):
        self.transfer = transfer
        self.sleep_ms = sleep_ms
        self.sequence = 0
        self.blocked = False

    def _exchange(self, op):
        self.sequence = (self.sequence + 1) & 255
        raw = self.transfer(op, self.sequence)
        if not isinstance(raw, bytes):
            raise CardError('Reader communication failed.')
        # The bridge can precede its reply with a slot-change notification.
        sync = raw.find(b'\x03\x06')
        if sync < 0:
            raise CardError('No reply from reader.')
        r = raw[sync:]
        expected = 0x81 if op in (STATUS, OFF) else 0x82 if op == SET_T1 else 0x80
        if (
            len(r) < 13
            or r[2] != expected
            or len(r) != 13 + r[3]
            or r[4:8] != bytes(4)
            or r[8] != self.sequence
            or _xor(r)
        ):
            raise CardError('Invalid reader reply.')
        if r[9] & 0xFC:
            if op == ON and r[10] == 0xFE:
                raise CardError('No card response. Insert the card fully and retry.')
            raise CardError('Card communication failed.')
        if (
            r[9] == 3
            or r[10]
            or (expected == 0x81 and r[3])
            or (expected == 0x82 and r[11] != 1)
            or (expected == 0x80 and r[11])
        ):
            raise CardError('Unexpected reader status.')
        return r[9], r[12:-1]

    def _block(self, op):
        state, block = self._exchange(op)
        if (
            state
            or len(block) < 4
            or block[0]
            or len(block) != 4 + block[2]
            or block[2] > 96
            or _xor(block)
        ):
            raise CardError('Invalid card response.')
        return block

    def _reply(self, op):
        block = self._block(op)
        # A waiting-time extension is a T=1 control exchange. Never replay
        # the request or advance the I-block sequence for the echo.
        remaining = MAX_WTX
        while block[1] == 0xC3:
            if not remaining or block[2] != 1 or not 1 <= block[3] <= 59:
                raise CardError('Invalid card wait request.')
            remaining -= 1
            block = self._block(0x600 + block[3])
        if len(block) < 6 or block[1] != self.pcb:
            raise CardError('Card response out of sequence.')
        self.pcb ^= 0x40
        return block[3:-3], block[-3:-1]

    def _start(self):
        # UART2 may have a transient error on the first exchange after boot.
        # Only retry GetSlotStatus. Never repeat an activation or an APDU.
        for attempt in range(3):
            try:
                state, _ = self._exchange(STATUS)
                break
            except (CardError, OSError):
                if attempt == 2:
                    raise CardError('Reader unavailable. Try again.')
                self.sleep_ms(250)
        if state == 2:
            raise CardError('Insert a card and retry.')
        self.blocked = True
        if state != 1:
            raise CardError('Slot was already powered. Retry.')
        state, atr = self._exchange(ON)
        if state or not atr:
            raise CardError('No card response. Check the contacts.')
        if atr != ATR:
            raise CardError('Unsupported card profile.')
        state, params = self._exchange(SET_T1)
        if state or params != PARAMETERS or self._block(IFSD) != b'\x00\xe1\x01\x60\x80':
            raise CardError('Card setup failed.')
        self.pcb = 0

    def power_down(self):
        # A late reply after removal may obscure the PowerOff ACK. Require
        # an independent, current status even when the ACK looked good.
        for attempt in range(3):
            if attempt:
                self.sleep_ms(250)
            try:
                self._exchange(OFF)
            except (CardError, OSError):
                pass
            try:
                if self._exchange(STATUS)[0] in (1, 2):
                    self.blocked = False
                    return True
            except (CardError, OSError):
                pass
        return False

    def _session(self, action, *args):
        if self.blocked:
            raise PowerUnknown()
        try:
            self._start()
            return action(*args)
        except OSError:
            raise CardError('Reader communication failed.')
        finally:
            if self.blocked and not self.power_down():
                raise PowerUnknown()

    def identify(self):
        return self._session(self._discover)

    def _discover(self):
        # Four named SELECTs, alternating N(S). A card can host all four.
        # A failed SELECT (6999) or an unsupported class from the previous
        # applet (6E00) says nothing about the other names on the card.
        found = []
        incomplete = False
        for op in (0x310, 0x311, CINEMA, 0x314):
            _, sw = self._reply(op)
            if sw in (b'\x69\x99', b'\x6e\x00'):
                incomplete = True
            elif sw not in (OK, MISSING):
                raise CardError('Applet check was inconclusive.')
            found.append(sw == OK)
        if incomplete and not any(found):
            raise CardError('Applet check was inconclusive.')
        return {
            'wallets': tuple(name for i, name in enumerate(WALLETS) if found[i]),
            'movie': found[2],
            'picture': found[3],
            'incomplete': incomplete,
        }

    def wallet_info(self, name):
        if name not in WALLETS:
            raise CardError('Unknown wallet.')
        return self._session(self._wallet_info, 0x310 if name == WALLETS[0] else 0x315)

    def _wallet_info(self, select):
        # The socket bypass hides swaps. Start cold, SELECT this exact AID
        # and only then send GET STATUS. Never return raw data or counters.
        if self._reply(select)[1] != OK:
            raise CardError('Wallet unavailable. Recheck the card.')
        data, sw = self._reply(0x312)
        if sw != OK or len(data) < 4:
            return None
        return {
            'protocol': '%d.%d' % (data[0], data[1]),
            'version': '%d.%d' % (data[2], data[3]),
            'setup': bool(data[10]) if len(data) >= 11 and data[10] in (0, 1) else None,
        }

    def read_media(self, kind, progress=None):
        count, approved = MEDIA[kind]
        # Recheck the profile and SELECT on every request, even from a menu
        # that just identified a card. The socket bypass hides card swaps.
        data = self._session(self._read, kind, count, progress)
        name = approved.get(hashlib.sha256(data).hexdigest())
        if not name:
            raise CardError('Unrecognized demo data.')
        return name, data

    def _read(self, kind, count, progress):
        if self._reply(kind) != (b'', OK):
            raise CardError('Demo unavailable. Recheck the card.')
        data = bytearray(80 * count)
        for i in range(count):
            part, sw = self._reply(0x400 + i)
            if sw != OK or len(part) != 80:
                raise CardError('Incomplete demo data.')
            data[i * 80 : (i + 1) * 80] = part
            if progress:
                progress(i + 1, count)
        return data
