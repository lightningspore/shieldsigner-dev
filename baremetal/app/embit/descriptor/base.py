# Copyright2020 Stepan Snigirev; MIT, see ../LICENSE.embit

from seedsigner_port.decode_platform import FeatureUnavailable
from io import BytesIO
from ..base import EmbitBase

class DescriptorBase(EmbitBase):
    """
    Descriptor is purely text-based, so parse/serialize do
    the same as from/to_string, just returning ascii bytes
    instead of ascii string.
    """

    @classmethod
    def from_string(cls, s, *args, **kwargs):
        return cls.parse(s.encode(), *args, **kwargs)

    def serialize(self, *args, **kwargs):
        stream = BytesIO()
        self.write_to(stream)
        return stream.getvalue()

    def to_string(self, *args, **kwargs):
        return self.serialize().decode()
