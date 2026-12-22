# Card Gallery

A card stores an entire public 160×120, 16-color picture. The Pico reads it
over SC1 and doubles each pixel to fill the 320×240 display. No image files
are needed on the Pico. This is a bench demo for the tested JCOP3 profile.

## Viewing

Load the full-pico-lcd RAM image and run
[full_pico_gallery.py](../micropython/full_pico_gallery.py) via USB.
For the original still viewer, change the final call to `run(False)`.
Seat a card, press OK and wait for the picture before removing it. The
presence bypass prevents automatic insertion detection. The viewer powers
the slot down before drawing the picture. If power-off cannot be confirmed,
disconnect power before swapping. RAM firmware must be reloaded after reset.

## Picture format

The 9,680-byte file has a 48-byte header (SSP1, two Fletcher sums in
accumulation order over all the remaining payload, 42 reserved zero bytes),
16 big-endian RGB565 colors, and 120 rows of 80 bytes, left pixel in the
high nibble. The checksum detects accidental corruption only.

From this directory, pack an indexed PNG with indices 0 through 15.

```sh
uv run --with pillow python pack.py alpine.png /tmp/alpine.bin
uv run --with pillow python pack.py moon.png /tmp/moon.bin
```

## Java Card

Use JDK 8, [Java Card SDK 3.0.3](https://github.com/martinpaljak/oracle_javacard_sdks/tree/b8a59c0e76454a0c8542dc49cd8b442fa6fd100c/jc303_kit)
and com.klinec jcardsim 3.0.5.11 with absolute paths.

```sh
JC_HOME=/path/to/jc303_kit JCARDSIM=/path/to/jcardsim.jar \
  mise exec java@zulu-8 -- sh build.sh /tmp/gallery-build
```

Output is shieldsigner/gallery/javacard/gallery.cap under the build directory.
The build and simulated checks do not touch the card. Provisioning uses a
separate temporary bench transport. The normal Pico viewer firmware exposes
only read operations for this applet.

Select F05353494D0101. P1/P2 form a big-endian byte offset. INS 40 with
CLA 80 writes 80 bytes at the next sequential offset, starting at zero.
INS 30 with CLA 80 and Le 50 hex reads 80 bytes after all 121 blocks are
written. There is no in-place replacement command. A completed applet
instance holds one image. The image is publicly readable and not for secrets.

If a read fails, the viewer discards the partial picture and tries up to
three power-off/status pairs. If POWER UNKNOWN appears, leave the slot
alone. OK retries shutdown only. After SLOT OFF, a separate OK press
starts a fresh read. Disconnect power before swapping if status stays unknown.
The regression test uses simulated interruptions and missing replies.
