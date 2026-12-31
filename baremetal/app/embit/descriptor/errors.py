# Copyright2020 Stepan Snigirev; MIT, see ../LICENSE.embit

from seedsigner_port.decode_platform import FeatureUnavailable
from ..base import EmbitError

class DescriptorError(EmbitError):
    pass

class MiniscriptError(DescriptorError):
    pass

class ArgumentError(MiniscriptError):
    pass

class KeyError(ArgumentError):
    pass
