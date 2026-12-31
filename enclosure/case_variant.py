"""Keep experimental builds separate from the published Mini print kit."""
from pathlib import Path
import sys

one_screw = "--one-screw" in sys.argv
legacy_guides = "--legacy-guides" in sys.argv
assert not (one_screw and legacy_guides)
guided = one_screw or legacy_guides
extra = 5 if one_screw else 0
variant = "enclosure-one-screw" if one_screw else "button-trial" if legacy_guides else "enclosure"
out = Path(__file__).resolve().parents[1] / "dist" / variant
