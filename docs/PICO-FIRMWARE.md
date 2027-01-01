# Load the full-size Pico test firmware

This development build runs in RAM. Removing power clears it. Leave the microSD and smartcard slots empty. Use public test data only.

A fresh checkout does not include the lab’s camera files. Confirm that you have them or a trusted build with a matching manifest before ordering hardware.

## Build the full-size image

If you already have a trusted full-size RAM build and its manifest, skip to [Load over USB](#load-over-usb).

For a local build, use a [project checkout](https://github.com/lightningspore/shieldsigner-dev) with the [bare-metal toolchain](../baremetal/docs/development.md#toolchain), pinned MicroPython and rkbin checkouts, and amd64 Docker. Check that `baremetal/.tools/` contains `sc3336-iq.json`, `isp-initial-parameters.bin` and `isp-awb-sdk.bin`. The [builder](../baremetal/tools/build_hello.py) checks their hashes. If any are missing, resolve that first.

Run from the repository root on your build machine.

```sh
mise exec -- uv run --python 3.13 python baremetal/tools/build_hello.py \
  --features full-pico-autostart --usb-serial ss-pico-lcd
```

Keep `baremetal/build/hello-download.bin` and `baremetal/build/hello-manifest.json` together. Check that the manifest lists `full-pico-autostart` and `ss-pico-lcd`. Other build profiles overwrite these same files.

## Load over USB

Use a Linux USB host with the [patched Rockchip loader](../baremetal/patches/README.md) and the same checkout. If you built elsewhere, copy both files into the host’s `baremetal/build/` directory. The [bench setup](../baremetal/docs/pi-bench.md#load-the-device) explains the loader location and USB permissions.

1. Remove the microSD card with power disconnected. Disconnect the bench supply. Connect the host to the Pico USB port with a data cable. The carrier USB-C port is power only.
2. Run `uv run baremetal/tools/pi_bench.py probe`. Look for exactly one Rockchip **Maskrom** device with ID `2207:110c`. Stop if the target is missing or ambiguous.
3. Replace `HEX` below with that device’s hexadecimal `LocationID`. The helper checks the target and image digest before loading RAM.

```sh
uv run baremetal/tools/pi_bench.py ram --location HEX
```

When the splash screen appears, [continue the device test](PICO-TEST.md#screen).

## Check all eight buttons {#buttons}

Run this last. It interrupts the app on the connected test board. Close any other USB console first, then run the following from the project root on the USB host.

```sh
mise exec -- uv run --python 3.13 --with pyserial==3.5 python \
  baremetal/tools/usb_console.py --serial ss-pico-lcd --timeout 195 \
  baremetal/micropython/full_pico_input_gate.py
```

Press and release each of the five left buttons and three right buttons individually within three minutes. Each one should disappear from the list. Look for **8/8 OK** on the display. If a button stays on the list, check that it moves freely with the cover off. Disconnect power before opening the case.

To return to the app, disconnect power, reconnect the Pico and [load the RAM build again](#load-over-usb).
