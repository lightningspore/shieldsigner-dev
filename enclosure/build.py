"""Render vendor-neutral case meshes using native OpenSCAD, then check them."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

from case_variant import self_tap, guided, legacy_guides, one_screw, out

root = Path(__file__).resolve().parents[1]
out.mkdir(parents=True, exist_ok=True)
scad = os.environ.get("OPENSCAD") or shutil.which("openscad")
if not scad:
    candidate = Path("/Applications/OpenSCAD.app/Contents/MacOS/OpenSCAD")
    if candidate.exists():
        scad = str(candidate)
if not scad:
    raise SystemExit("Install OpenSCAD or set OPENSCAD to its executable")


def source(part):
    if guided and part in ("button", "retainer-left", "retainer-right"):
        return ["-D", f'render_part="{part}"', "-D", f"legacy={str(legacy_guides).lower()}",
                str(root / "enclosure/guided-buttons.scad")]
    if one_screw and part != "button-fit-coupon":
        return ["-D", f'render_part="{part}"', "-D", "floor_z=-28.4", "-D", "camera_front_z=-17.6",
                "-D", "camera_screw_pitch=31", "-D", "closure_x=[-83.6,83.6]",
                str(root / "enclosure/one-screw.scad")]
    return ["-D", f'render_part="{part}"', str(root / "enclosure/case.scad")]


extras = ("lcd-post", "test-shim") if self_tap else ()
for part in ("base", "bezel", "button", "retainer-left", "retainer-right", "camera-tray", "camera-clamp", "service-cover", "button-fit-coupon") + extras:
    subprocess.run([scad, "-o", str(out / f"{part}.stl"), "-D", f"self_tap={str(self_tap).lower()}", *source(part)], check=True)
for check in ("check_meshes", "check_assembly", "check_access"):
    subprocess.run([sys.executable, str(root / f"enclosure/{check}.py"), *sys.argv[1:]], check=True)
preview = "retainer-right" if legacy_guides else "base" if one_screw else "assembly"
subprocess.run([scad, "-o", str(out / f"{preview}-draft.png"),
                "--imgsize=1400,900", "--viewall", "--autocenter", "-D", f"self_tap={str(self_tap).lower()}", *source(preview)], check=True)
