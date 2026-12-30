# Raspberry Pi 5 bench

Use a Pi 5 running 64-bit Raspberry Pi OS with a graphical session, uv and
a checkout of the same revision as the build machine. Connect the full-size
Pico by USB data cable. Point the Pi camera at the Pico LCD. Point the
Pico camera at the Pi HDMI display using the printed QR stand.

Run these commands from the repo root. The probe lists the development
console, the Rockchip loader inventory and camera tool availability.
Inspect the individual results. The probe alone does not qualify the bench.

```sh
uv run baremetal/tools/pi_bench.py probe
uv run baremetal/tools/pi_bench.py photo
uv run baremetal/tools/pi_bench.py qr --seconds 30
```

The photo needs rpicam-still. Run the QR display from the Pi desktop session.
Escape dismisses it. Without --seconds it just generates the PNG. The
stimulus is fixed public text. On local X11, --verify-screen with zbarimg checks the desktop QR payload.

## Load the device

Build on the existing Mac or x86 host. The vendor packaging step uses an
amd64 Docker image. Copy the matching hello-download.bin and
hello-manifest.json into baremetal/build/ on the Pi from a trusted build.

```sh
mise exec -- uv run --python 3.13 python baremetal/tools/build_hello.py --features full-pico-lcd --usb-serial ss-pico-lcd
```

Build the [patched loader](../patches/README.md) natively on the Pi in
baremetal/.tools/rkdeveloptool. Give the bench user USB and serial access
to the board. Leave the agent unprivileged. With exactly one target in
Maskrom, replace HEX with its LocationID from probe. This downloads to
volatile RAM only. A digest checks consistency with the supplied manifest.

```sh
uv run baremetal/tools/pi_bench.py ram --location HEX
```

## Check the physical screen

Use the photo to find the upright LCD rectangle in camera pixels. Substitute
its left, top, width and height below. The LCD command interrupts the running
demo and draws the existing color test. It checks the USB completion message,
then samples all eight stripes in a fresh camera frame. Calibrate framing
and exposure before treating a failed bar check as a board fault.

```sh
uv run baremetal/tools/pi_bench.py lcd --box 160 120 960 720
```

Evidence goes under ignored baremetal/logs/pi-bench. Use only public test
screens. Review images for private information before attaching them to
Codex. Physical Pi, USB and camera checks remain pending.

For the Debian VM, USB StreamCam and display checks see the [Proxmox lab log](proxmox-lab.md).
