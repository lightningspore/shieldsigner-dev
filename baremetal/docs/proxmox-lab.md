# ShieldSigner HDMI and USB lab

The dedicated Debian 13 amd64 guest drives a small HDMI display under the
printed stand. Aim the Luckfox camera at the display. A separate USB camera,
if fitted, can observe the LCD. The existing OS builder stays independent.

## Commissioning log · 2026-12-30

- Preflight found a Cezanne Radeon (1002:1638) alone in its IOMMU group.
  The only advertised reset method was bus reset. USB and audio functions
  share the bus. Avoid a manual bus reset. Check for active clients and
  verify remote access before releasing the host display.
- Started a full clone of the Debian 13.4 cloud-init template. Use q35,
  the template's BIOS boot mode, four virtual CPUs, 2 GiB RAM and a 30 GiB
  disk. Keep automatic start disabled. Retain the virtual display and
  QEMU guest agent for recovery.

## Operating boundaries

Use public test patterns only. Never put wallet material in camera captures,
terminal logs or test fixtures. Assign individual USB ports after identifying
the device on each. The Pico changes USB identity during RAM download.
Recheck the loader location inside the guest every time.

## Guest setup and first checks

- Confirmed Debian 13.4, DHCP, cloud-init completion, the QEMU guest agent
  and SSH. Compare the SSH host fingerprint against the agent console.
  Keep separate administration and unprivileged bench accounts. Use only
  public SSH keys for provisioning.
- Installed Xorg, XFCE, Mesa, firmware-amd-graphics, v4l-utils, zbar-tools,
  uv and Codex CLI 0.180.0. The bench account has video, render and dialout
  access. A guest udev rule grants its group access to USB 2207:110c.
  Local tty1 starts a bench session automatically. Keep the lab physically
  controlled. Codex login is separate.
- Host saw HDMI-A-1 with preferred mode 1024×600. The MPI7002 HID device
  stays on the host. Passed the Logitech StreamCam (046d:0893) through as
  USB 3. Three 640×480 MJPEG frames arrived as the bench user and were
  discarded. This verifies transport only.
- Saved the host driver's own amdgpu_vbios on the host after checking its
  ROM signature, declared length, checksum and PCI ID. Keep it off Git.

To check the USB camera without saving images, identify the capture node first.

```sh
v4l2-ctl --list-devices
timeout 8 v4l2-ctl -d /dev/video0 --set-fmt-video=width=640,height=480,pixelformat=MJPG \
  --stream-mmap --stream-count=3 --stream-to=/dev/null --verbose
```

## First passthrough trial

1. Shut down only the lab guest. Map the isolated GPU function as PCIe with
   its verified ROM. Keep virtual VGA as the boot display. Leave HDMI audio,
   USB controllers and the host kernel command line alone.
2. Clear the GPU's sysfs reset_method for this boot before starting the
   guest. Proxmox reported a reset failure and continued. This setting is
   volatile. Recheck it and the IOMMU group after any host restart.
3. Guest amdgpu bound the Cezanne device. No EDID was read, the HDMI connector
   reported disconnected, SMU commands timed out and Xorg stalled. A camera
   frame showed a dark corner of the monitor. SSH login later stalled while
   systemd-logind waited on a GPU fence. The QEMU guest agent still worked.
4. Built rkdeveloptool from the pinned checkout in [the patch notes](../patches/README.md)
   with autoreconf -fi, configure and make. The Pico's individual physical USB
   port was passed through. One Maskrom target appeared in the guest. The
   full-pico-lcd RAM download reported success, then the expected ss-pico-lcd
   console timed out. No persistent flash or smart card commands were run.
5. Tried guest-only amdgpu.dpm=0 and amdgpu.runpm=0 with a modesetting Xorg
   configuration using the Radeon PCI address, shadow framebuffer and no
   acceleration. Synced filesystems and forced a guest reboot via the agent
   after normal reboot stalled.

## Recovery

Use the guest agent if SSH stalls. Stop only the lab guest before removing
its hostpci mapping. Move the guest's GPU-specific Xorg file out of
/etc/X11/xorg.conf.d and remove the guest GRUB override, then run update-grub.
Keep virtual VGA available. Check driver ownership before restoring the
host's GPU reset method to default and rebinding amdgpu. If the device is
wedged, schedule separate host maintenance. Do not reset the shared PCI bus.

## Second trial and usable checks

Shutdown stalled waiting for logind after the guest driver reported a failed
ASIC reset. The VM alone was reset. Its second boot fetched the expected
Cezanne VBIOS from the ROM BAR but MODE2 reset failed with -95. Reprobing
with dynamic power management enabled failed with -62. Removed both trial
configuration overrides and regenerated the guest GRUB configuration.
The Proxmox host stayed online. Physical HDMI is blocked. A future cold
start trial should reserve the GPU before the host driver initializes,
with remote recovery and a maintenance window for the other workloads.

XFCE started on Virtual-1 at 1280×800. ZBar decoded the fixed public payload
from a Proxmox virtual framebuffer capture. This does not verify HDMI output
or decoding by the Luckfox. The StreamCam timed out at 1280×720 with guest
xHCI errors. The harness now uses 640×480 MJPEG and validated a JPEG there.
The monitor was partly out of frame. Center it before optical assertions.

Run in a bench login shell. The deployment contains the bench subset of
the project. Codex CLI requires interactive sign-in on first use.

```sh
cd ~/shieldsigner
uv run baremetal/tools/pi_bench.py probe
v4l2-ctl --list-devices
uv run baremetal/tools/pi_bench.py photo --video /dev/video0
DISPLAY=:0 xrandr --listmonitors
DISPLAY=:0 uv run baremetal/tools/pi_bench.py qr --seconds 30
```

Photos and reports are under baremetal/logs/pi-bench. Remove private
captures immediately. Use the [RAM loading procedure](pi-bench.md#load-the-device)
only with one identified target. Require the expected console after download.
For the LCD test point the StreamCam at the Pico LCD, add --video /dev/video0
to the lcd command and supply a rectangle measured in the 640×480 frame.

## Repeatability and restart procedure

Five additional independent StreamCam opens produced valid 640×480 JPEGs.
The VM's virtual display also passed three consecutive public QR readbacks
at the monitor's 1024×600 resolution. For a local X11 test, run

```sh
DISPLAY=:0 uv run baremetal/tools/pi_bench.py qr --seconds 3 --verify-screen
```

This decodes an in-memory desktop capture using zbarimg and checks the
exact public string. The screenshot is discarded. Report the display name
separately to distinguish virtual and physical tests.

With a maintenance window approved, checked for active jobs, startup flags,
guest agent responses and remote access. Cleanly shut down the lab and the
idle builder. Prepared a temporary GRUB entry using the current kernel and
initrd, reserving the single Cezanne GPU for VFIO by PCI ID and preventing
amdgpu and the system framebuffer from claiming it. Used a normal host
reboot. On LVM, explicitly clear next_entry with grub-editenv after boot
and remove the temporary menu entry. Verify existing guests first, restore
the previously running builder manually, check USB locations again and
keep lab autostart disabled. Avoid a second host restart without scheduling it.

### Host recovery checklist

The temporary boot was requested. The host became unreachable on both
LAN and Tailscale. Do not infer guest health from the reboot command.
If GRUB is visible, choose the original Proxmox VE GNU/Linux entry for
recovery. The test entry suppresses the local GPU console after firmware
handoff, so a dark monitor alone is inconclusive. Check power, Ethernet
link and any firmware or GRUB message before further intervention.

Once connected, verify the boot ID changed. Check /proc/cmdline, clear
the test selection, confirm the GRUB environment and move only the lab
test entry out of the GRUB directory. Verify pve-guests, networking,
storage, time synchronization, guest agents and the builder's previous
state before resuming any experiment. Record the outcome here.

### Host recovered · 2026-12-30 13:32 MST

Confirmed a changed boot ID and the temporary kernel parameters. Cleared
the GRUB next entry and moved the trial file out of the GRUB directory.
Normal boot defaults remain in place. The cause of the extended offline
interval is unknown. LAN, Tailscale, storage, time sync, pve-guests and all
three service VM agents responded. Restored the builder and checked Docker.
No host units were failed. These are infrastructure checks only.

Verified the GPU group and USB locations again. Disabled the GPU bus reset
for this boot and started the lab manually. VFIO claimed only the GPU.
The guest initialized amdgpu and the SMU. Reused the modesetting Xorg
configuration with acceleration off. The StreamCam captured a frame,
and the Pico appeared in Maskrom.

HDMI did not report a monitor. Forcing the connector on and applying a
1024×600 test mode produced an active scanout. After disabling XFCE
compositing the QR readback passed. The operator still observed a blank
panel. Reverted the connector to automatic detection. No EDID was
available from any guest display connector. Do not treat a forced
connector status or software readback as proof of a working panel.

After the operator reconnected HDMI, automatic detection, a driver hotplug
request and direct EDID reads on the guest display buses still returned no
monitor. The USB touch controller remained enumerated on the host. Its
presence does not establish HDMI video or panel backlight operation.

The operator confirmed the physical outputs are one HDMI and one Mini
DisplayPort. The guest's logical connector list does not describe the
number of external sockets. Use the single HDMI socket for this test.

### HDMI detected after reseating the monitor end

The operator reported a loose monitor-side HDMI plug. With automatic
detection restored the guest read 256 bytes of EDID and HDMI-1 selected
the preferred 1024×600 at 60.04 Hz. X11 QR readback passed again at that
mode. Check both ends of the HDMI cable before changing driver settings.
The operator confirmed the QR appeared on the physical HDMI panel.
The StreamCam captured only a narrow strip of the screen at the top of
the frame and mostly the surface below it. The camera was zoomed to 2×.

### Optical QR check passed

Set the StreamCam to 1× with `v4l2-ctl -d /dev/video0 --set-ctrl zoom_absolute=100`.
The full QR then fit in the frame. ZBar recovered the exact public payload
from the 640×480 camera JPEG and three more independent live captures.
This verifies the VM → HDMI panel → StreamCam path. The Luckfox camera
is a separate test. Temporary photos were removed.

## After the move · host display helper

The host came back on its ordinary kernel command line. Its amdgpu driver
saw the 1024×600 panel. The panel USB and Rockchip device had swapped ports.
Removed the lab GPU assignment and moved the guest's Radeon Xorg override
out of the active directory. The lab can boot with virtual VGA alone.
Do not start GPU passthrough again from this state. The earlier live handoff
stalled the guest and consumed a host maintenance window.

For the public stimulus, use [bench_fb.py](../tools/bench_fb.py) and the
[fixed QR grid](../tools/bench-qr.txt) on the host. No desktop, network
listener, guest root access or host package install is required. The grid
encodes the same public payload as pi_bench.py including a four-module
quiet zone. The helper checks geometry, reads back the frame and exits
after 1–600 seconds. Use openvt with a free tty8 and wait mode to restore
the previous VT. Run from an administrative SSH session. Example after
copying the two files into a root-owned directory:

```sh
systemd-run --unit=ss-qr --collect /usr/bin/openvt -c 8 -s -w -- \
  /usr/bin/python3 -I /opt/shieldsigner-bench/bench_fb.py 300
```

Verified the public payload with ZBar on the host framebuffer. This is a
software display check. The new mount and Luckfox camera require their
own optical check. The first post-move VM RAM load stopped on the loader's
0x472 request, then 0x471 failed. The host reported USB error -71 during
re-enumeration. Detached the Pico USB mapping to isolate the VM transport.

The host root hub reports no port power switching. Re-enabling just the
Pico port did not recover enumeration. Reset or unplug the Pico before
the next direct RAM trial. The prepared full_pico_camera.py exports
320×240 luma for host-side decoding. It has not yet run on the board.

### Direct RAM retries

A physical cable reconnect restored Maskrom. The pinned patched loader
ran directly on the host with a non-root identity, no networking and
access restricted to the identified USB node. It verified the image
digest before the RAM transfer. The default Linux USB sequence lost the
console after the loader disconnected. Setting bit 0 of the verified
Pico port's [quirks attribute](https://github.com/torvalds/linux/blob/v6.17/Documentation/ABI/testing/sysfs-bus-usb)
selects a single-reset enumeration attempt. The next trial reached
1209:0003 and the RV1103 product string, then configuration failed with
-71. Next experiment adds the [control transfer delay](https://github.com/torvalds/linux/blob/v6.17/Documentation/admin-guide/kernel-parameters.txt)
for 1209:0003 only. Both changes are runtime settings. Preserve any
existing flags on the system. Recheck the physical port after any move.

The control delay trial reached ss-pico-lcd and started the camera script.
It returned the marker after capture but disconnected before the luma
export. The first retry-capable build enumerated on attempt four. Bulk IN
transfers repeatedly returned -71 while bulk OUT completed. Ctrl-] reached
the board and returned it to Maskrom. A second load exhausted the three
retries during enumeration. See [USB console notes](hardware/usb-console.md)
for the subsequent PHY trial and the byte-for-byte stress test.

The full-size PHY build passed two consecutive USB stress runs across a
warm reset. Both Linux quirks above remain runtime-only and will be lost
on reboot. The SC3336 on the mounted Pico captured the public test grid
at scale 14, horizontal offset -140 on the 1024×600 monitor. The host
decoded the expected payload from the reduced frame and three consecutive
640×480 exports with tools/check_pico_frame.py. Centered targets clipped
and offsets -85 and -95 missed. Recheck alignment after moving the stand.

## Full-size native application on the stand

Build from the repository root. Use the first command for scripted gates or
the second to run the frozen application on load. The two commands replace
the same output file. Verify the current manifest, serial and SHA256 before
the RAM download. The full application took about 30 seconds to reappear as
a USB console here. Allow up to a minute before trying a reset.

```sh
mise exec -- uv run --python 3.13 python baremetal/tools/build_hello.py --features full-pico-lcd,native-ui --usb-serial ss-pico-lcd
mise exec -- uv run --python 3.13 python baremetal/tools/build_hello.py --features full-pico-autostart --usb-serial ss-pico-lcd
```

The full-size app uses a dedicated MicroPython build directory to keep the
panel width and board bindings separate from Mini builds. The full-size build now selects the native LVGL 320×240 layout with a
640-byte RGB565 stride. The original full-size trials below used a centered
240×240 canvas. The Mini and headless builds retain the square layout.

The [Smartcard Tools bench record](app/smartcard.md) covers the reworked
SC1 slot, read-only wallet detection, the two demo files and recovery
after dropped replies. On 2027-01-02 the board ran source `cdca520`
with download SHA-256
`0500ce7edeb3eb2acf0733c4641fb04aeb9e900de8ba5f77ffc1e7482ad22435`.
The rebuilt raw image matched the loaded firmware byte for byte at
`7c656ecadcd99bc3d49464c3a5f748a94ec229948be9ec8acaa6cc66635b7cfa`.
The download package changes on repacking. The Pico returned to the
foreground app with slot power confirmed off. No persistent install was made.
Run micropython/app_boot_flow_gate.py for scripted splash, warning and Home.
Run micropython/full_pico_input_gate.py with a 195 second USB timeout to
collect eight distinct physical controls via HardwareButtons. Press one at
a time, releasing between presses. It reports missing keys after 180 seconds.

### Optical checks

Start with the [repeatable ScanView sweep](app/optical-sweep.md) for
bounded application checks, two-axis positioning and public UR playback.
The manual procedure below remains useful for a single long observation.

Use public test fixtures only. Generate a grid file on the workstation and
put it beside a temporary copy of tools/bench_fb.py in a dedicated RAM
directory on the monitor host. The helper reads only bench-qr.txt. Blank
lines separate frames. Stop the previous helper before switching targets.
Use the spare VT procedure above. Example for the animated case, with the
second command run on the monitor host from that RAM directory:

```sh
mise exec -- uv run --with segno --with urtypes --with embit python baremetal/tools/bench_fixtures.py ur-psbt baremetal/build/bench-qr.txt
openvt -c 8 -s -w -- /usr/bin/python3 -I "$PWD/bench_fb.py" 120 --scale 11 --offset -150 --fps 3
```

`--offset` and `--offset-y` move the grid right and down from the panel
center, in pixels. Negative values move left and up. Both default to
zero. The helper rejects positions that would cut off the quiet zone on
the panel. Scale is an upper bound. For a 41-module grid on this monitor,
the maximum is 14 pixels/module and the vertical travel at that size is
only ±13 pixels. A grid that fits the monitor can still extend past the
camera frame.

Prepend `CASE='ur-psbt'` (or the corresponding case below) to a temporary
copy of micropython/optical_scan_gate.py and run it via tools/usb_console.py
with `--serial ss-pico-lcd --timeout 85`. Check the completed result against
tools/optical_scan_test.py. The Pico itself runs ScanView and decodes the
camera stream. The monitor host only supplies pixels. A console timeout
alone leaves the scan running until interrupted.

| Public case | Scale | Offset | Observed on 2026-12-30 |
| --- | ---: | ---: | --- |
| address | 14 | -140 | Exact address, AddressVerificationStartView in 2666 ms |
| seedqr | 14 | -145 | SeedFinalizeView in 2246 ms, 12 words with expected first and last |
| ur-psbt | 11 | -150 | PSBTSelectSeedView in 16830 and 12069 ms, 1 input, 2 outputs, SHA256 prefix 866d61b13e2a65d7 |

The animated target uses 12 original fragments plus 12 redundant fountain
frames at 3 fps. The first success included progress logging. The repeat
used the unmodified scan gate. At scale 12, offset -140 the original 12
frames stalled at 66% in a 45 second trial. Scale 13 at -137 missed all
frames. Glare, lens focus and placement matter. These are bench results
for one setup, with no cold boot, smart card or production qualification.

Check the saved USB log independently on the workstation. Pick the same
case that was displayed. The verifier requires a clean completion marker
and checks the view and public fixture fields.

```sh
mise exec -- uv run --with segno --with urtypes --with embit python baremetal/tools/bench_fixtures.py ur-psbt --verify < serial.bin
```

### Application checks on the full-size prototype

The scripted app image SHA256 was
`222aa34cc153e3862f637a6e157523ff8151faf6d7d64eccdeb8e014669409cb`.
Results below are for RAM runs on 2026-12-30 with public fixtures.

- The actual app splash, warning and Home rendered through LVGL. The LCD
  accepted two direct NV12 conversions and the UI returned to Home after
  camera capture. This verifies transfers and framebuffer state. Independent
  optical inspection of the LCD is a separate check.
- All eight physical switches reported unique expected events in order
  through HardwareButtons. The first window expired without input. The
  successful second log included a preceding interrupted Tools scan. The
  original host parser included its traceback in the new result. Replaying
  the raw log from the unique echoed upload marker confirmed all eight
  events, the PASS line and the matching completion token. The console
  now separates these runs. Injected masks also passed debounce, hold,
  repeat, release, wraparound and display bounds checks.
- Controller scan, finalize, options and Home passed. Repeated and
  out-of-order fragments, missed frames, interruption cleanup and the
  real camera idle shutdown passed. The wake test originally used an
  80 ms idle timeout, shorter than a full SPI repaint. The test now uses
  1500 ms. Wake consumed the key and 20 overlay cycles held the same heap
  usage. Production idle settings were unchanged.
- Cancellation left the test transaction unsigned. A separate scripted
  approval signed the public fixture, reconstructed the animated output
  from framebuffer pixels and checked signatures. The Specter animated
  QR test passed restart, cancel and 20 teardown cycles. Standard and
  compact 12- and 24-word SeedQR exports and idle clearing passed.

- The Tools test requires a separate physical QR. Generate the `text`
  fixture with tools/bench_fixtures.py. Show it at scale 16, offset -145
  and allow 240 seconds for micropython/tools_extra_gate.py. The first
  attempt without a target timed out. With the target the app returned
  the exact public string and passed the scripted transcription, full-screen
  QR, dice and BIP85 password checks. The system RNG remains unavailable.
- Five xpub display routes passed, including mainnet and testnet public
  fixtures, and 20 repeated UI teardown cycles held stable heap usage.
- The address gate passed all 11 public fixtures, including index 999,
  the 1000-address cutoff, cancellation, format mismatch and idle wipe.
  Allow 240 seconds on this panel. The settings schema parser passed.

### Automatic launch

The full-pico-autostart image SHA256 was
`01e83893eef90035d3ccdf76963160cf889addd225bce70cf8b9e607af7dd057`.
The console appeared about 28 seconds after the loader returned. Wait for
the development warning before running micropython/app_autostart_gate.py.
This interrupts the app intentionally. The test verified one boot, the
warning screen, a cleared framebuffer and stopped camera after interruption.
The RAM settings test passed with the full-size display profile. The real
animated optical scan repeated in 14227 ms with matching fixture fields.
USB stress passed 512 rows (217088 bytes), zero firmware retries or errors.
Reload the same image to leave the real app running. The image is volatile.
Never use real seeds on this development console.

### Full-width LCD follow-up

On 2026-12-30 the full-pico-autostart RAM image with SHA256
`bd15f27e23bfdfffcb3595b24e989acbfb157220d3ccd382a2ff564cce22fa03`
passed startup and the native Home gate. Decode the ui_gate.py USB log
with tools/decode_ui_frame.py. The captured Home image was 320×240
(153600 RGB565 bytes), with 8-pixel outer menu margins. This is a
framebuffer capture, not an external photograph of the LCD.

The SC3336 preview now samples the entire 640×480 frame at half resolution.
The Mini samples its centered 480×480 crop. The scan overlay test verified
both x=0 and x=319 changed from black to white on the center row, plus
red conversion, progress UI, blanking and 20 stable teardown cycles.
The public transaction gate passed cancel and approval, including decoding
the animated QR export from the landscape framebuffer.
The physical camera decoded the 24-frame animated monitor target in
18519 ms with the expected SHA256 prefix 866d61b13e2a65d7 and route
PSBTSelectSeedView. A clean RAM reload restores interactive startup.

### Scan performance and focus follow-up

See [the scan timing and focus procedure](app/scan.md#full-size-preview-timing--2026-12-30).
The first full-width timing build used 4 MHz. The next full-size display
target was 10 MHz. See the [current full Pico default](app/scan.md#full-pico-default-after-visual-check--2026-12-31). A visible live preview and LCD writes do not establish
SPI signal margin. Use public fixtures only.

During a follow-up after the long focus sessions, the board returned to
Maskrom once. The retained exception record reported reason 5, LR 0x8f616
and DFSR 1. The faulting instruction at 0x8f60e in the bbcaa4f3 image
mapped to lv_obj_get_screen. This is separate from the earlier USB -71
symptoms. A forced saver remained active after disabling it before a
timer tick. The UI bridge now dismisses it synchronously on disable,
before the scanner can replace the saved screen. This is a plausible
failure path. The original crash has not been conclusively attributed.

At 6 fps, offset -128, the first two animated scans took 6.839 and 4.402
seconds. A third took 51.679 seconds and completed after switching back to
3 fps at -150. Prefer the original 3 fps fixture for repeat comparisons.

The full-pico-autostart RAM build with SHA256
2465b1160689ed2a6e16efa021dac7f04b6ef1776b8a27cf2e3da9b25b020d32
booted to the warning screen. The saver probe reported inactive
immediately after disable. Four wake-and-scan cycles passed with stable
heap usage. The QR gate passed normal, rotated, inverted and binary
cases including full-resolution fallback. At 3 fps and offset -128,
three runs without progress logging took 5.470, 17.207 and 8.371 seconds.
One earlier trial during position testing took 42.342 seconds.
All 14 scan results checked across the late trials matched the fixture.

### Sustained QR tests

The [full-size Pico results](app/scan.md#full-size-pico-results-after-scheduling-changes)
record the measured RAM build, source cadence, end-to-end timings and
optical loop rate. Use `bench_fb.py` with `--scale 11 --offset -128 --fps 5`
for new comparisons. The 3 fps rate above reproduces the earlier runs.

The player accepts 1–20 requested symbols/s. It checks each write by
reading back the framebuffer and skips expired time slots after a slow
write. Record the skipped count alongside the scan log. A successful
readback does not measure panel refresh. For the [source rate sweep](app/camera-performance.md#animated-source-rate)
use the public 30-byte fragment fixture and add `--light 24` or `--light 255`.

Run the public optical gate repeatedly and check the transaction hash
and route in each completed serial log. Keep the VT active throughout a
set. Changing the display or fixture during a run invalidates the timing.

### Touchscreen QR demo

The MPI7002 (0484:5750) reports primary touch coordinates matching the
1024×600 Linux framebuffer. Build the public samples and menu on the
workstation with Arial Bold or DejaVu Sans Bold installed.

```sh
mise exec -- uv run --python 3.13 --with pillow --with segno --with urtypes --with embit python baremetal/tools/build_touch.py
```

Copy `baremetal/build/touch/public.zip` and
[`bench_touch.py`](../tools/bench_touch.py) to the root-owned directory
`/run/ss-pico/touch/` on the host. The adjacent local preview.png shows
the initial layout. Wait for any ss-qr run to finish and start from tty1
with tty8 free. Run this command over SSH on the host.

```sh
systemd-run --unit=ss-touch --collect -p NoNewPrivileges=yes \
  -p PrivateNetwork=yes -p ProtectHome=yes -p PrivateTmp=yes \
  -p ProtectSystem=full /usr/bin/openvt -c 8 -s -w -- \
  /usr/bin/python3 -I /run/ss-pico/touch/bench_touch.py
```

The helper opens the panel input and display, drops privileges and runs
until exit, VT change or reboot. It does not access the signer. The
files in /run disappear on reboot.

- Tap **Rotate** to turn the controls clockwise by 90° at a time. The QR
  stays under the camera. Rotation resets on launch.
- Select either animated UR PSBT. Tap the FPS value to pause or resume,
  use −/+ for 1–12 FPS and tap the sample again to restart. The bar
  shows playback position. Check scan completion on the signer.
- Select a numeric 12- or 24-word SeedQR, testnet address or text sample.
  Use −/+ or tap the size to change magnification. The 12-word sample
  matches Testnet PSBT and Testnet address. Both SeedQRs use public
  zero-entropy test vectors. Never fund these wallets.
- Hold **Hold exit** for 1.5 seconds and release to return to the console.
  For remote exit, send SIGTERM only to the demo process with
  `pkill -TERM -fx '/usr/bin/python3 -I /run/ss-pico/touch/bench_touch.py'`.

### Paired preview benchmark

Keep the public ur-psbt target playing continuously at a single rate
during each set. Use scale 11, offset −128 and the full Pico DMA image.
Run the optical gate twice per pair. Prepend `CASE='ur-psbt'` and
`FORCE_SYNC=True` on separate lines to the first script and use
`FORCE_SYNC=False` for the second. Reverse the order every other pair
to reduce ordering effects. The synchronous case hides scan_present
during preview startup and uses the same firmware's fallback. The gate
restores ScanPreview.begin on exit. No firmware reload is required.

Capture each usb_console.py invocation's complete stdout separately,
including the echoed script. Keep timeouts and failures in the record.
Use zero-padded filenames in capture order and separate folders for each
source rate. On the workstation, run the following for each set.

```sh
mise exec -- uv run --with segno --with urtypes --with embit python baremetal/tools/scan_compare.py baremetal/build/pairs/5fps/*.log
```

The comparison checks the public fixture and USB completion marker,
requires one run of each mode per pair and checks the DMA counter delta
against full paints. It pools first-to-last intervals for rates and
reports median total ScanView time separately. A missing or invalid run
invalidates the pair. Report any incomplete pairs alongside the results.
