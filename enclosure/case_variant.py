"""Keep experimental builds separate from the published Mini print kit."""
from pathlib import Path
import sys

self_tap = "--m2-pan" in sys.argv
assert not (self_tap and "--one-screw" in sys.argv)
one_screw = "--one-screw" in sys.argv or self_tap
legacy_guides = "--legacy-guides" in sys.argv
assert not (one_screw and legacy_guides)
guided = one_screw or legacy_guides
extra = 5 if one_screw else 0
variant = "enclosure-m2-pan" if self_tap else "enclosure-one-screw" if one_screw else "button-trial" if legacy_guides else "enclosure"
out = Path(__file__).resolve().parents[1] / "dist" / variant
