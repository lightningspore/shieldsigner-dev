# Full Pico optical measurements

This is a repeatable development bench for the SC3336, RV1103 and the live
640×480 preview. Keep the camera fixed and aim it only at public fixtures.
Use a RAM development build on a dedicated board. The USB console interrupts
the running app. The logs contain no captured frames. Use the normal ScanView
optical gate separately for fragment assembly, UI and routing.

## Reproduce a light sweep

Run from the repo root with the usual mise environment. Generate a matched
grid and probe, for example for the public address.

```sh
mkdir -p baremetal/build/light
uv run --python 3.13 --with segno --with urtypes --with embit python baremetal/tools/bench_fixtures.py address baremetal/build/light/bench-qr.txt
uv run --python 3.13 --with segno --with urtypes --with embit python baremetal/tools/camera_light.py address > baremetal/build/light/probe.py
```

Stage the grid next to a copy of `tools/bench_fb.py` on the dedicated Linux
display host. Use the existing spare VT procedure with the touch demo stopped.
On the 1024×600 panel, run `python3 bench_fb.py 60 --offset -128 --scale 13
--dark 0 --light 64` from tty8. The helper checks every framebuffer write.
Keep the same geometry and panel settings between builds. With the panel
already showing the target, run this on the USB host.

```sh
uv run --python 3.13 --with pyserial==3.5 python baremetal/tools/usb_console.py --serial ss-pico-lcd --timeout 45 baremetal/build/light/probe.py > baremetal/build/light/probe.log
uv run --python 3.13 python baremetal/tools/camera_light.py report < baremetal/build/light/probe.log
```

Vary the light value from 255 down to 0. Equal values form a blank control.
Use `seedqr` with scale 14, or `ur-psbt` with scale 11, fragment 30 and
5 symbols/s. Match the case and fragment size in both generation commands.
Probe options include `--count`, initial exposure `--seed` (lines), AE override
`--target` (0 uses calibration) and `--no-decode` (observe free-running AE).
A symbol outside the generated set fails the probe. The script restores the
initial settings, closes preview and checks teardown.

Rows report elapsed ms through decode, acquire ms, decode ms, exposure lines,
gain code, one-based fixture index (0 for a miss), and luma at sorted indices
15 and 284 with the arithmetic mean between them. Luma uses 300 central samples.
First ISP and preview-ready times are measured in firmware from acquisition
start. First hit includes opening preview. Tail FPS uses the last half of the
samples, including sampling overhead. Hits include duplicates. Panel values are
digital gray codes. Room light, panel response and focus affect the results.

## 2027-01-01 reference run

Full Pico autostart RAM image SHA-256
`dd1997218fbe46ff57131225d3685f562e1c1b6672d3779f556f9ab582168240`.
Default seed 122, calibration AE, dark 0, one 36-frame address run per level.

| Light | Ready ms | First hit ms | Hits | Tail FPS |
| ---: | ---: | ---: | ---: | ---: |
| 255 | 764 | 788 | 36 | 30.09 |
| 160 | 773 | 795 | 36 | 29.98 |
| 96 | 812 | 836 | 36 | 30.09 |
| 64 | 810 | 931 | 35 | 30.04 |
| 40 | 766 | 898 | 35 | 30.04 |
| 24 | 777 | 1000 | 34 | 28.48 |
| 12 | 765 | — | 0 | 8.10 |
| 0 | 819 | — | 0 | 7.51 |

At 255 and 64 the animated fixture matched 68/68 and 67/68 attempts.
The public SeedQR matched 28/28 at 255. Gray 150 on 200 matched 35/36.
Alternating 255 and 40 every two seconds gave 128/132, with the phase
unsynchronized to preview start. These are individual observations on one
mounted board. Repeat near the threshold before choosing production defaults.

## Four-frame preview start

Image `e5734af599b1b19f56c41732d57fae83be653eb2ee151d11308fc5c8e349bc62`.
Changed only Full Pico live preview. Observe alternating completions twice per
slot and compute the mean of three periods. Keep the 30–40 ms acceptance range,
terminal pause at a frame boundary, DMA checks and subsequent control settling.
Still capture and the raw diagnostic retain ten frames.

Across the same 13 cases above, median first ISP fell from 693 to 493 ms and
median ready from 779 to 585 ms (ranges 764–836 and 564–722 ms). First address
hit at 255 fell from 788 to 589 ms. The eight address counts were 36, 36, 36,
35, 35, 35, 0, 0. SeedQR, low contrast and step counts matched the reference.
Animated counts fell to 65/68 and 55/68. All 13 dim misses were spaced
198–202 ms apart, consistent with a frame crossing each 200 ms symbol
transition. Do not use duplicate hit counts alone to judge animated scans.

The application gate checked content, expected views and SPI DMA completion.
Address at 255 took 910 ms and SeedQR at 40 took 1226 ms. The 1-input,
2-output public PSBT matched in each of four trials.

| Light | Symbols/s | Attempts/s | Total ms |
| ---: | ---: | ---: | ---: |
| 255 | 5 | 20.43 | 4196 |
| 64 | 5 | 22.19 | 4182 |
| 255 | 10 | 17.68 | 3516 |
| 64 | 10 | 17.15 | 2682 |

Attempt rates include UI and fragment processing over the first-to-last
attempt span. Total times also include opening and routing. Starting fountain
fragment and transition phase vary across runs.

## Stop counting after proof of RAW DMA

Image `8170afeed1c8ee33a5734f85b6d050863b81144418e1958ff6e8385671bf98aa`.
Keep the full sentinel fill of both RAW slots. For preview, stop the uncached
read after the first word differs. A failed buffer still gets checked to the
end. The diagnostic still reports an exact count. As before, this check only
establishes a nonempty transfer. Frame order, error flags and ISP completion
are checked independently.

On the same 13 openings, first ISP median was 240 ms. Ready median was 324 ms
(range 323–344 ms), down 260 ms from the four-frame version. Address hits
matched the reference at all eight levels. First hit at 255 was 347 ms.
Animated counts were 60/68 and 55/68, step 127/132, low contrast 35/36 and
SeedQR 28/28. The six application cases passed again. Address took 670 ms
and dim SeedQR 991 ms. PSBT attempts/s at levels 255 and 64 were 22.00 and
21.31 at 5 symbols/s, then 17.81 and 20.86 at 10 symbols/s.

## Build-time calibration selection

Image `a4f59cd9fbe16379e199a3d3efe9627bb6ce99c505120031b67c86361ebc8b37`.
The ARM feedback code was parsing a 432,259-byte file on every open.
Its only inputs are sensor_calib and the first scene's ae_calib and wb_v32.
The build script now selects all three subtrees and reparses the compact file
to check equality. The build tool still verifies the full source hash.
The 24,136-byte result also passed an independent comparison preserving float
tokens as strings. The RAM package shrank from 3,461,568 to 3,054,016 bytes.
Adding a new calibration consumer requires reviewing this selection.

The same 13 runs gave 240 ms median first ISP and 290 ms median ready
(range 287–308 ms). The bright address first matched at 312 ms. The address
counts were 36, 36, 36, 35, 35, 35, 0, 0. Animated 68/68 and 55/68, step
127/132, low contrast 35/36, SeedQR 28/28. All application checks passed.
Address took 634 ms and dim SeedQR 959 ms. PSBT attempts/s at levels 255
and 64 were 22.02 and 20.90 at 5 symbols/s, then 20.90 and 20.37 at 10.
These short trials do not establish a minimum rate.

## Session-only color controls

Full Pico hardware build `62e4f34ecfe140320dca313b3dcd7f0ff9fb5bc47e93a335df0aa8f7d3047e7b`.
The [ARM comparison](../../../reverse-engineering/rkaiq/README.md#color-processing-acp--cproc)
establishes the control encoding. The replay selects full-range Y and C, so
the optional CPROC setup enables all three range bits before the first trigger.
The ordinary no-argument path keeps its original bypass.

```python
import camera

camera.init()
camera.start_preview(contrast=160, saturation=0)
try:
    frame = camera.next_preview()
    # Consume this NV12 view before requesting another frame.
finally:
    camera.stop_preview()
```

Brightness, contrast, saturation and hue accept integers 0–255, defaulting
to 128 when another keyword is supplied. Set saturation to 0 for monochrome.
Settings live only for that preview. There is no change to still capture,
the Mini or browser simulator. Do not infer additional entropy from processing.
The light probe accepts these four names as command-line switches.

With the public address at 0/255, USB probe `micropython/camera_color_gate.py`
checked invalid arguments, a rejected second start, nine open/stop cycles and
restoration. First-frame central luma means for bypass, neutral, brightness
160 and brightness 96 were 61, 61, 93 and 34. Contrast 64 and 192 yielded
central luma spreads of 43 and 130 (neutral 87). Saturation 0 produced no
sampled chroma deviation from 128. Reopening with no arguments returned to
mean 61. This demonstrates the controls on this board, without proving pixel
identity between neutral and bypass.

### Finding the noise floor

Separate 30-frame reference runs at levels 22, 20, 18, 16, 14 and 12 gave
28, 28, 22, 7, 0 and 0 hits. At 16, AE targets 40, 64, 100 and 140 yielded
8, 5, 10 and 1 hit in 24 each. At 14 all four gave zero. In a second pass
at 16, bypass, contrast 192, contrast 255, brightness 160 and combined
contrast 192/brightness 144 gave 0, 8, 0, 3 and 9 hits in 30 each. Again
none read level 14. Leave the exposure and CPROC defaults unchanged. The
same near-threshold configuration can give quite different results between runs.

The generated contrast 160, saturation 0 probe decoded 36/36 at 255.
All six default application gates passed again. Website checks, both
desktop/mobile journeys and browser optical tests passed after rebuilding
the simulator receipt and WebAssembly from the shared camera binding.
