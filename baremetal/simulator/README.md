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

## Browser simulator

The site at `/simulator/` boots the full-size Pico application in a dedicated
Web Worker. Its WebAssembly module runs the frozen `seedsigner_boot.py` entry,
MicroPython controller, views, native LVGL screens, ZXing QR reader, UR decoder
and the port's wallet libraries. It uses the full-size LCD configuration and
the same landscape patches. The browser supplies button masks, time, synthetic
NV12 camera frames and a 320×240 canvas for the RGB565 framebuffer. Emscripten
Asyncify lets the blocking firmware yield during sleep, capture and GC.

Use arrows and Enter, or click the board buttons. Keys 1–3 follow the device
screen's own auxiliary key bindings. Left then OK usually returns from a menu.
The scanner exits on Left or Right. For Tools → New seed with the camera icon,
wait for the first five frames, press OK to capture, then Left to reshoot or
Right to accept. The worker shifts a fixed grayscale texture over every subject,
even the empty view. This supplies varying test frames to the unchanged camera
checks. The grain is predictable and cannot provide secure entropy.
Changing the camera target changes pixels
only. The running firmware decides when to end a scan, reject a QR or retain
partial progress. Restart destroys the worker and boots a fresh application
with the selected camera target. The initial development warning is part of
the firmware. The browser does not expose the USB console.

Use only public data. Never enter real secrets or fund a generated wallet.
The demo can sign the synthetic PSBT locally. It has no broadcast, real sensor,
persistent storage, USB, smart card or hardware entropy. Hardware-dependent or
unported flows can be unavailable. Browser performance says nothing about Pico
timing, optics, or power behavior.

### Rebuild and verify

Use the pinned native checkouts for the application, screens and LVGL described
above, plus the firmware source caches for MicroPython (including its
`lib/micropython-lib` submodule), PCRE2, libsecp256k1 and ZXing-C++. See
`web/build.sh` and `web/native.sh` for the paths and commit checks. Install
Emscripten 4.0.23 with emsdk in `baremetal/.tools/emsdk` or activate it in your
shell. Use Rust 1.93.1 with the `wasm32-unknown-emscripten` target, make and
CMake. From the repository root run the following commands.

```sh
mise run baremetal:web:build
mise run website:check
mise run website:dev
# In another terminal
UI_BASE_URL=http://127.0.0.1:8030 mise -C website run ui:simulator
```

The build writes to `baremetal/build/web` and copies the generated
`signer.js`, `signer.wasm`, `NOTICE.txt` and `samples.json` to
`website/static/simulator/`. Regenerate these when the firmware changes.
Use `mise run baremetal:web:samples` for camera-only changes. The samples use
the touchscreen testbed grids, two public BIP39 vectors, harmless text and
a synthetic testnet transaction with ten systematic UR fragments. The exporter
verifies that the frames reassemble to the original CBOR. Review the outstanding
upstream screen and icon notices in
[the license inventory](../../firmware/lvgl-app/licenses/README.txt) before public distribution.

The browser checks compare native Home framebuffer hashes, open menus including
Settings → Version, test camera targets, review a testnet spend through the
signed QR display and confirm a clean restart. See the on-page walkthrough
for the same exercise with the public 12-word seed. With `zbarimg` installed,
set `VERIFY_SIMULATOR_QR=1` on the UI test to independently decode the LCD
output, compare the transaction with the original fixture and verify its
signature with embit.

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
