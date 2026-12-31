# Desktop LCD and Pico comparison

Run from the repository root with the pinned application, screens and LVGL
checkouts in dist/firmware/sources/lvgl, a native C/C++17 compiler, Rust,
mise and uv. See [the native UI notes](../ui/README.md) for source setup.
The workstation build uses its own disposable build/desktop tree and never
replaces the ARM archive.

```sh
mise run baremetal:desktop
mise run baremetal:desktop:check
```

Use the arrows to move, Enter or Space to select and 1–3 for auxiliary
keys. Esc returns Home. S saves a native 320×240 PNG in baremetal/build/desktop.
Close the window to exit. Scan offers public SeedQR, animated UR PSBT and
address examples. The animation loops at six source frames per second.
Its bar illustrates playback position. The preview uses the same Rust NV12
conversion, native scan overlay, fonts, LVGL bridge and RGB565 output as the
Pico. The menu examples exercise widgets and return selection indices.
The desktop fixture browser does not run the wallet controller, decode a
camera stream, sign or write settings. Use public samples only.

The offline check presses keys through the native input driver, checks the
selection events and compares nine raw LCD hashes against frames.json.
Inspect the PNGs when a hash changes. Update the baseline only after
reviewing the images and comparing them with the matching device build.

## Run on the hardware

Use a dedicated development Pico with no private data or pending work.
This interrupts the foreground app and reinitializes its in-memory controller.
Build the ARM library with `mise run baremetal:ui:library:build`, then load
the matching full-pico-autostart RAM image using the
[lab procedure](../docs/proxmox-lab.md#full-size-native-application-on-the-stand).

```sh
mise run baremetal:desktop:hil
SS_BENCH_SSH=your-lab-alias mise run baremetal:desktop:hil
```

Choose one command. The first uses a local USB console with serial
ss-pico-lcd. The second uses the existing Linux stand with SSH access,
the Pico at 1-1, and the checked-in tools/usb_console.py installed under
/run/ss-pico/check/baremetal. The lab account needs setpriv to drop to
the non-root owner of baremetal/logs with dialout access. Pyserial must
be installed or staged in /run/ss-pico/check. No credentials are stored.

The gate runs the real splash, development warning and Home through the
original controller, tests eight forced screensaver transitions, then
replays the desktop menu cases and a deterministic synthetic preview.
It leaves the console at the REPL with a static Home screen. To return to
interactive use, restart the foreground app from the development REPL.

```python
from seedsigner_port.controller import Controller
from seedsigner_port.renderer import Renderer
from seedsigner_port import boot

Controller._instance = Renderer._instance = None
boot.run()
```

The pass/fail table and baremetal/build/desktop/comparison.json compare the
desktop and Pico independently of the committed baseline. A missing case,
wrong event, startup mismatch, traceback or incomplete USB transcript fails
the run. A matching shadow framebuffer does not verify LCD glass, physical
switches or camera optics. Use the [optical test](../docs/proxmox-lab.md)
and full_pico_input_gate.py for those separate checks.

### Optional optical gate

Select the public 24-word zero-entropy target on the bench touchscreen.
At the current alignment use Small. Set `SS_PUBLIC_SEEDQR=1` on the
hardware command to add a live camera scan using ScanView. The device
checks the destination and every word locally and reports elapsed time.
A missing or clipped target fails the run on timeout. Interrupt any
remaining scan before moving the rig or presenting another target.
