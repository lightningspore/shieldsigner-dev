# Copyright2020 Stepan Snigirev; MIT, see ../LICENSE.embit

from seedsigner_port.decode_platform import FeatureUnavailable
from .errors import DescriptorError

def polymod(c, val):
    c0 = c >> 35
    c = (c & 34359738367) << 5 ^ val
    if c0 & 1:
        c ^= 1056006543753
    if c0 & 2:
        c ^= 730107360018
    if c0 & 4:
        c ^= 118834127661
    if c0 & 8:
        c ^= 236335490938
    if c0 & 16:
        c ^= 430795026429
    return c

def checksum(desc):
    """Calculate checksum of desciptor string"""
    INPUT_CHARSET = '0123456789()[],\'/*abcdefgh@:$%{}IJKLMNOPQRSTUVWXYZ&+-.;<=>?!^_|~ijklmnopqrstuvwxyzABCDEFGH`#"\\ '
    CHECKSUM_CHARSET = 'qpzry9x8gf2tvdw0s3jn54khce6mua7l'
    c = 1
    cls = 0
    clscount = 0
    for ch in desc:
        pos = INPUT_CHARSET.find(ch)
        if pos == -1:
            raise DescriptorError("Invalid character '%s' in the input string" % ch)
        c = polymod(c, pos & 31)
        cls = cls * 3 + (pos >> 5)
        clscount += 1
        if clscount == 3:
            c = polymod(c, cls)
            cls = 0
            clscount = 0
    if clscount > 0:
        c = polymod(c, cls)
    for j in range(0, 8):
        c = polymod(c, 0)
    c ^= 1
    ret = [CHECKSUM_CHARSET[c >> 5 * (7 - j) & 31] for j in range(0, 8)]
    return ''.join(ret)

def add_checksum(desc):
    """Add checksum to descriptor string"""
    if '#' in desc:
        desc = desc.split('#')[0]
    return desc + '#' + checksum(desc)
