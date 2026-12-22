# Card Cinema

The two demo cards each hold a self-contained 12-second silent pixel animation.
The whale card has the submarine scene and the mountain card has the space
flight. Earlier gallery data remains on each card. The viewer defaults to movies.

Load the full-pico-lcd RAM image and run
[the viewer](../micropython/full_pico_gallery.py) from the USB REPL.
Press OK with the card seated. Wait for playback before removing the card.
Playback uses RAM after confirmed slot shutdown. KEY1 pauses or resumes.
OK exits to the card prompt. After swapping, press OK again. The bypass
prevents automatic insertion sensing. POWER UNKNOWN means to leave the
card in place and press OK to retry shutdown, or disconnect USB power.

## Build and checks

Use JDK 8, Java Card SDK 3.0.3 and jcardsim 3.0.5.11 as for the
[gallery applet](../image-card/README.md). From this directory run

```sh
uv run --with pillow python animate.py
JC_HOME=/path/to/jc303_kit JCARDSIM=/path/to/jcardsim.jar mise exec java@zulu-8 -- sh build.sh /tmp/movie-build
```

The original artwork and timelines are built into dist/movie-card as
binary movies and GIF previews. The Java Card converter creates
shieldsigner/movie/javacard/movie.cap in the selected build directory.
The simulator checks one sequential upload and readback across reset.
Neither build command connects to a physical card.

## Format and storage

AID F053534D560101 uses 300 blocks of 80 bytes. The public applet accepts
one sequential upload per instance. Its protocol matches Gallery with a
24,000 byte limit. Command 80 50 00 00 04 returns the persistent memory
estimate and next write offset as two big-endian shorts. Both cards
reported the API maximum 32767 after allocation. This is not an exact
capacity or a guarantee of a contiguous allocation.

FLM1 stores a 48-byte header, 16 RGB565 palette entries, a 160x120 packed
background, indexed sprites and 144 frame lists at 12 fps. The header
includes sprite count, frame count, fps, one reserved byte and two Fletcher
sums over bytes 4 onward with the checksum positions zeroed. Sprite records
contain width, height and two pixels per byte. Index zero is transparent
in sprites. Frame records start with the number of draws followed by triples
of sprite ID, X+64 and Y+64. The rest is zero padded. No executable code is
loaded by the Pico from the card. The temporary installation bridge is
absent from the normal firmware.
