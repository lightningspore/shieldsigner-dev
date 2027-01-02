# Full Pico optical measurements

This is a repeatable development bench for the SC3336, RV1103 and the live
640×480 preview. Keep the camera fixed and aim it only at public fixtures.
Use a RAM development build on a dedicated board. The USB console interrupts
the running app. The logs contain no captured frames. Use the normal ScanView
optical gate separately for fragment assembly, UI and routing.

The [Rust reader and ISP experiments](camera-reader-and-isp.md) continue
these measurements with a new daytime baseline.

## Reading these results

The sections below follow the experiments in order. Earlier measurements
document intermediate firmware. Start with the following sections for
current behavior.

| Question | Where to look |
| --- | --- |
| What is running on the bench? | [Current firmware and tests](camera-reader-and-isp.md#faster-search-while-aiming) |
| How do I reproduce the scan tests? | [Bench profiles and verified outputs](optical-sweep.md) |
| Does room lighting matter? | [Measuring glare](camera-glare.md) and [checking AE targets](optical-sweep.md#choosing-a-scan-exposure-for-the-bench) |
| What happens when a small code enters view? | [First read after a blank panel](optical-sweep.md#first-read-after-a-blank-panel) |
| How quickly can the camera start? | [Sensor wakeup](camera-reader-and-isp.md#overlapping-white-balance-setup) and [repeated openings](camera-reader-and-isp.md#shared-isp-copies-and-feedback) |
| What does the actual app achieve? | [Animated QR density and speed](camera-reader-and-isp.md#animated-qr-density-and-speed) and [earlier results](#animated-source-rate) |
| Is the sensor, ISP or decoder taking the time? | [Meter fields](#live-metering), [reader timing](camera-reader-and-isp.md#moving-the-reader-into-rust) and [display timing](camera-reader-and-isp.md#faster-conversion-of-the-live-isp-output) |
| How does a moving symbol affect the reader? | [Window tracking](#following-a-full-resolution-read) and [light changes](#recovering-from-a-light-change-during-qr-hold) |
| How dark can the target get? | [Dim targets and moving symbols](camera-reader-and-isp.md#live-results) and [false positives](camera-reader-and-isp.md#rejecting-unconfirmed-micro-qr-candidates) |
| Which controls can I adjust? | [Color](#session-only-color-controls), [flicker](#anti-flicker-frequency), [exposure](#fixed-exposure-for-repeatable-comparisons) and [Bayer denoising](camera-reader-and-isp.md#sc3336-spatial-bayer-denoising) |

Panel levels are digital values on one display at fixed geometry. An
attempt is a frame handed to the decoder. A match is a verified result,
including repeats. For useful throughput, compare the time to reconstruct
the same payload at the same source rate. Never interpret a 30 Hz preview
as 30 distinct decoded fragments per second.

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

For a decoding run, compare `tail_fps` with `tail_matches_per_s`. The
first completion in the tail starts the clock. Subsequence rates count
attempts or verified matches after that completion, through the final
row. `unique_symbols` covers the entire run. `longest_miss_streak` helps
spot lost tracking. `median_hit_decode_ms` and `median_miss_decode_ms`
are computed separately across all samples, or null for an empty group.
Only fetch timing is meaningful when decoding is disabled.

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

## Reducing noisy QR input

The original 320×240 fast pass discarded three samples from each 2×2
cell. At high gain the new pass averages all four with integer rounding.
The full-resolution ZXing retry and the original NV12 buffer are unchanged.
The live Full Pico path selects the mean at a reported gain code of 2048
(16×) or greater. Below this, the fast pass still takes the top-left sample.
See [decoder and ARM check](../../qr/README.md#reader-boundaries).

The table gives matched address frames out of 30 and second-half attempts/s.
Each column is a separate pass. The first three are point sampling, a 2×2
mean with word loads, and the same mean with paired loads. The last adds a
separable 1-2-1 blur after averaging. Transition phase and noise vary.

| Gray | Point | Mean | Paired loads | Extra blur |
| ---: | ---: | ---: | ---: | ---: |
| 22 | 28 / 26.3 | 28 / 20.0 | 28 / 30.0 | 28 / 28.1 |
| 20 | 28 / 24.8 | 28 / 20.1 | 28 / 30.0 | 28 / 26.4 |
| 18 | 22 / 23.4 | 28 / 20.0 | 27 / 30.1 | 5 / 9.9 |
| 16 | 7 / 16.4 | 19 / 14.6 | 22 / 27.7 | 22 / 24.7 |
| 14 | 0 / 7.6 | 0 / 7.5 | 0 / 7.5 | 0 / 7.5 |
| 12 | 0 / 8.3 | 0 / 7.5 | 0 / 7.8 | 0 / 7.6 |

The extra blur was dropped. The 32-bit mean cost about 28 ms per decode
at 22. ARM disassembly showed ordinary eight-byte copies split into two
loads. Using aligned LDRD on the normal, uncached DMA mapping reduced this
to 17.7 ms. Applying paired loads also to point sampling reduced the average
bright decode from 17.6 to 12.9 ms (36 frames, first three excluded).
The six application routes passed on that build. This does not imply 30 LCD
paints/s. The decoder, fragment parser and LCD have different costs.

| Experiment | RAM image SHA-256 |
| --- | --- |
| Point | `a4f59cd9fbe16379e199a3d3efe9627bb6ce99c505120031b67c86361ebc8b37` |
| Mean | `a4c42ea5104db3b2333197fe2e04f7ea38ffb4ac85d424517f09995cb140c0e3` |
| Paired mean | `561bd997207323a0e2b3e2a766bcf2767f40648ab9660ee085bf19373b57b2bb` |
| Extra blur | `ac5203393f3008a01a4911df70a2aaf629c2e190dbbe4e2b8a63e20ce044bd59` |
| Paired mean and point | `ee6515c3223385570990ebc510d02c6968cf4a56b4909a7207f575b3f87de108` |

## Anti-flicker frequency

On the Full Pico, call `camera.settings(flicker_hz=60)` while stopped to
prepare AE for 60 Hz lighting, `50` to return to the pinned IQ default, or
`0` to disable mains quantization. This stays in RAM across sessions, like
the exposure seed. It affects automatic shutter selection during preview and
still capture. The [original selector comparison](../../../reverse-engineering/rkaiq/ae-flicker-equivalence.json)
covers 57 cases. There is no automatic frequency detection. The first sensor
seed and shorter automatic shutters need not be multiples of a mains period.

Use `--flicker-hz` on the light probe for a temporary override, or run
`micropython/camera_flicker_gate.py` against a dim public address.
With the paired-load image, 20 frames each at 50, 60, off and back to 50
passed on gray 40, 96 and 0. At 40 the final line counts were 1224,
1020, 1224, 1224. At 96 they were 408, 680, 739, 408. The expected
10 ms and 8.33 ms steps are 408 and 340 lines in this mode. Invalid
values and changes during preview were rejected. These tests verify shutter
selection. The HDMI panel does not establish optical banding under mains lamps.

### Combined optical regression

Image `ad2cac6d6889584f1eb5cfa17f1a9a3384060aaf583bb66a90da2975032331d1`
with the extracted reducer passed all eight application checks. The ARM
reference checked 1,843,200 reduced pixels with guard bytes. The host suite
passed 179 tests. Website and browser tests passed at both viewport sizes.

| Public target | Gray | Hit frames | Tail attempts/s |
| --- | ---: | ---: | ---: |
| Address | 255 | 48/48 | 29.99 |
| Address | 24 | 47/48 | 30.07 |
| Address | 18 | 58/60 | 29.99 |
| Address | 16 | 51/60 | 29.96 |
| Address | 14 | 1/36 | 7.51 |
| Blank | 0 | 0/48 | 7.50 |
| Animated PSBT, 5 symbols/s | 24 | 28/86 | 15.01 |
| SeedQR | 18 | 54/56 | 29.97 |

In the separate app gate, the address and dim SeedQR routes took 624 and
954 ms. PSBT verification at gray 255 and 64 took 4188 and 4284 ms at 5
symbols/s, then 1906 and 1908 ms at 10 symbols/s. At gray 40 and 8 symbols/s
the PSBT completed in 2574 ms. At gray 24 and 5 symbols/s it completed in
4178 ms (18.03 attempts/s). The 20 attempts/s target is still conditional,
especially under dim animation. Level 14 is unreliable even with the new
reducer. Raising contrast to 192 gave only 2/30 in one pass there.

## Fixed exposure for repeatable comparisons

Full Pico development image
`a8c2917ffc5c6933aac40e7fc27697358141b6eb764fc5eac59a0b8e755c5b57`.

```python
import camera

camera.init()
camera.start_preview(exposure_lines=408, gain_code=256)
try:
    frame = camera.next_preview()
    print(camera.settings()['exposure_lines'])
finally:
    camera.stop_preview()
```

On this sensor mode one line is approximately 24.5 µs. Use 1–1352 lines
and a gain code of 128–99614. Gain defaults to unity (128). To set gain
supply the line count too. The code is a requested multiplier in Q7 units.
The sensor implements this with coarse stages and quantized fine steps.
The register writes are read back before the stream starts. The feedback
session uses the same initial exposure record and keeps it fixed. Metering
and automatic white balance continue. Color controls may be combined with
these keywords. Ending the session releases the override. A subsequent
ordinary preview or still capture uses its own automatic exposure again.

For a reproducible scan, supply `--exposure-lines 408 --gain-code 256`
to the probe generator. It rejects mixing manual settings with an AE target,
nondefault seed or flicker override. The gate checks reported controls on
every frame. The regular `--seed` option only sets the initial automatic
exposure and is distinct from holding the shutter fixed.

With a stationary public address at 255, `micropython/camera_manual_gate.py`
checked invalid values, 12 frames per setting and automatic restart. The
central mean after the first two frames was 48 at 61 lines, 65 at 122 lines
and 88 at 244 lines with unity gain. At 122 lines and gain code 256 the mean
was also 88. Brightness 160 shifted the 122-line unity case from 65 to 97.
Both endpoints (1/128 and 1352/99614) ran, followed by a repeat at 122/128
with mean 65. These are numerical checks using a fixed optical setup.

A sweep at level 16 returned 27/30, 26/30 and 24/30 for 1352/5800,
1224/6400 and 1020/7680 (lines/gain code). At level 14 none of eight fixed
combinations exceeded 3/30. For a level 24 animated PSBT, 1352/3500,
1224/4100, 1020/4864, 816/6144 and 680/7360 gave 32, 33, 33, 30 and 27
matches out of 72. Shortening the shutter at similar overall exposure did
not consistently improve reads. The unmodified app routes passed seven times,
including three complete dim PSBT scans at 5 symbols/s with 50, 60 and 50 Hz
timing (4245, 4183 and 4236 ms). Keep fixed controls optional.

The hardware gates, 179 host tests, target checks for camera-test, isp-test,
isp-3a-test, runtime-board and full-pico-autostart, and the rebuilt web
simulator checks passed. The manual controls are hardware-only.

## Live metering

See the [SC3336 response measurements](../hardware/sc3336-response.md)
for how long it takes a control change to reach RAW pixels. That test
tracks a transient at high gain, including changes that preserve
average brightness.

On Full Pico hardware, `camera.meter()` returns a dictionary for the most recent
preview frame, or `None` while closed. Opening the preview already prepares
frame 1. The first fetch returns that same frame and arms the next request.
Reading the meter does not acquire another image. The session holds scalar
summaries only. Use `--meter` with the optical probe for per-frame rows in
the JSON `meters` list.

| Field | Meaning |
| --- | --- |
| frame | One-based preview frame number |
| sensor_period_us | Startup measurement scaled by the current frame length, independent of application FPS |
| frame_lines | Programmed sensor frame length including blanking, 1360 at startup |
| exposure_us | Integration time from the current calibrated record, rounded to µs |
| exposure_lines, gain_code | Controls associated with this frame |
| ae_mean_q8 | Corrected, weighted AE grid mean multiplied by 256 |
| awb_red_q8, awb_blue_q8 | Red and blue Gain1 multipliers × 256 associated with this frame |
| focus_v1, focus_v2, focus_h1, focus_h2 | Directional RAWAF window A sums divided by 1024 and truncated, or None when disabled |
| ae_p05, ae_p50, ae_p95 | Nearest-rank percentiles of the corrected 256-bin AE histogram, or None for an empty histogram |
| suggested_lines, suggested_gain_code | AE proposal before manual override or QR hold |
| sensor_submissions | Cumulative successful preview arm operations writing sensor controls, including the initial arm |
| manual | Whether exposure is fixed for this session |
| raw_wait_us | Time waiting for an eligible completed RAW buffer, including remaining control settling |
| isp_us | Time programming and waiting for the ISP output, including completion, readback and slot checks |
| feedback_us | Time reading statistics and computing exposure, white balance and the next configuration |

The AE grid and histogram describe the ISP measurement domain. They do not
equal the central output samples in the light probe. Light-probe rows omit
frame_lines as well as exposure_lines and gain_code already present in the regular
rows. A manual flag of 1 indicates fixed exposure. The first frame is
prepared by startup, so its RAW wait and steady-state ISP fields are
`None`. Use `camera.timings()` for first ISP and preview-ready intervals.
The optical report accepts both the original 11-field meter records and
14-field records with durations. It reports `tail_stage_medians` when
durations are available. These three fields exclude the MicroPython
caller, separate staging and sensor submissions, QR decoding and the LCD.

Image `b64d871de15680ba3d6fa2b8cee8ac211e5a6d3df2e5fb046982a4d190111a1e`
passed `micropython/camera_meter_gate.py`. The two fixed 16-frame sessions
reported 1495 and 5980 µs at 61 and 244 lines. Both held one submission.
The automatic session reached 408 lines (10000 µs). All reported a 33333 µs
period. The probe verified the control association and closure after each
session. The Rust tests cover empty, single-bin, exact-rank and maximum-count
histograms.

Five 96-frame passes without decoding at gray 255, 64, 24, 16 and 0 settled
to 29.99–30.01 fetches/s. On 132 animated frames at gray 24, all 44 matches
took over 38 ms to decode. None of the shorter attempts matched. At gray 40,
131/132 matched and none took over 38 ms. After frame five there were no
further sensor writes in either run. This timing split motivated inspecting
the fallback reader, independently of exposure settling.

On an address alternating between 255 and 40 every two seconds, the camera
kept 408 lines and gain 152 after the first update. The dim output mean sat at
26 while the AE histogram's 95th percentile was 2. Repeated QR successes
renewed the 200 ms hold. On a 255/16 return to bright, the central mean
stayed around 191 and the 95th percentile saturated at 255. These are useful
reproductions for testing when the preview should resume automatic control.

## Measuring motion blur on the Full Pico

Use `camera.start_preview(focus_meter=True)` on a public test target,
call `camera.next_preview()` and read `camera.meter()`. Always call
`camera.stop_preview()` in a finally block. The flag is a strict boolean.
The ordinary camera path leaves RAWAF disabled. For a series, the
light probe's `--focus-meter` option also enables `--meter`. Its
`focus` rows contain the frame number, red and blue gains and the
four focus fields in the order above. An incomplete measurement
fails the session. The [hardware gate](../../micropython/camera_focus_gate.py)
checks five consecutive previews and rejects invalid arguments.

The [ARM and ISP32 notes](../../../reverse-engineering/rkaiq/FOCUS.md)
describe the four filters, frame association and validity checks.
Each total uses the existing statistics buffer. No second pixel pass
is necessary. The white-balance fields come from the parameters used
for the completed image. The ISP's current registers can already hold
the next frame's gains.

### Measuring the noise floor

The [40 chart runs](../../evidence/camera-focus-bars.csv) use diagnostic
RAM image `51e161b87897086e` and the same 45 register values as the
opt-in meter. All 3,840 frames signaled completion. On successive
frames the preceding Gain1 readback matched the associated gains.
This is one test fixture and one reworked unit.

The chart was a 71×71 grid of eight-pixel squares, centered at panel
offset (−145, 10). For each cell the dark bit was either constant,
column parity, row parity or their exclusive OR. Dark was 0 and light
was 24, including the outer background. The first five cells of the
top row carried the source slot index, low bit first, outside the
measurement window. Use the same 60 Hz writes, three ticks per slot
and stationary or 72-tick sine motion as the
[shutter sweep](optical-sweep.md#separating-shutter-time-and-gain).
All 96 frames were checked per case. The CSV uses medians after
discarding six startup frames. No QR matched these charts.

For each gain and channel, take the mean of the two uniform-field
medians as an approximate floor. Subtract it from the moving and
stationary medians before dividing the former by the latter. Panel
x projects mostly onto camera y in this mount. Use V1 for vertical
bars and H1 for horizontal bars.

| Exposure | Gain | Vertical bars | Horizontal bars | Checkerboard V1 | Checkerboard H1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 30 ms | 28× | 25.5% | 98.2% | 15.5% | 13.9% |
| 20 ms | 42× | 33.3% | 98.2% | 32.0% | 31.4% |
| 15 ms | 56× | 39.5% | 98.6% | 38.1% | 37.6% |
| 10 ms | 84× | 46.2% | 98.4% | 44.5% | 44.3% |
| 5 ms | 168× | 50.3% | 99.2% | 52.3% | 52.0% |

The uniform V1 floor rose from about 33,461 at 10 ms to 73,497 at
5 ms. At that point raw detail alone overstates the benefit of the
shorter exposure. The comparison includes panel refresh, motion
steps and rolling shutter. It cannot separate their effects or
measure optical resolution directly. Use a real scan to assess
whether more detail actually speeds up message completion.

### Does a low focus score predict a miss?

The score belongs to the image that just arrived. Using it one frame
late can reverse the result. Keep trying every frame in the scanner.

The [per-frame focus readings](../../evidence/camera-isp-focus.csv.gz)
come from the [27 sharpening trials](../../evidence/camera-isp-sharp.csv).
Each of the three scenes ran nine times. We used a public 24-symbol
deck at 20 symbols/s and gray 24. The motion period was 72 ticks.
The stationary deck still changed symbols. All 2,592 rows contain the
trial, frame, public symbol index (zero on a miss) and the four RAWAF
sums in meter units. The check verifies the association with the
symbol trace and recomputes each second-half focus median.

```sh
mise run baremetal:camera:focus
```

Within each trial, compare V1 for every hit with every miss and give
half credit for ties. The table averages that fraction over nine trials.
The same 92 target frames (3 through 94) allow offsets of −2 to +2.
At 50% the score has no preference. A value below 50% means hits tend
to have a lower score than misses.

| Scene | Previous frame V1 | Same frame V1 | Following frame V1 |
| --- | ---: | ---: | ---: |
| Moving, 30 ms | 77.6% | 88.4% | 73.1% |
| Moving, 10 ms | 64.0% | 79.6% | 64.0% |
| Stationary, 30 ms | 12.6% | 91.0% | 47.2% |

All four planes separated hits from misses best at zero offset in
each scene. Stationary outcomes were strongly periodic. Three attempts
apart, 822 of 837 hit/miss pairs agreed, versus 289 of 855 one attempt
apart. At roughly 30 attempts/s, three attempts span two symbol periods.
That timing is specific to this setup.

For a second check, replace the lowest 23 V1 attempts per trial with
misses, retaining the time slots and the four outside frames. Break ties
in frame order. This retrospective ranking needs the entire trial.
It cannot measure time saved by a live implementation.

* In stationary scans, ranking by the previous score erased 206 reads
  in 207 masked slots. One of nine messages failed to finish and the
  other eight finished later. Ranking by the current score erased 34
  reads and preserved all nine completion attempts.
* In motion at 10 ms, even the current score erased 13 reads. Nine
  trial and symbol combinations vanished entirely. At 30 ms the same
  test erased no hits. Both moving groups were already incomplete
  before removing reads.

The host scanner and independent assembly check agree for the original
traces and all five offsets. Compare [controlled position changes](optical-sweep.md#which-parts-disappear-during-motion)
before inferring anything about handheld use from the stationary timing.

## Recovering from a light change during QR hold

The live preview can now release a renewed QR hold early. Two consecutive
corrected AE histograms must agree on the direction and AE must propose at
least a twofold increase or decrease in lines × gain. The dark trigger is
p95 ≤ 12. The bright trigger requires both median ≥ 96 and p95 ≥ 250. These
thresholds are specific to the measured ISP domain. A single spliced symbol,
missing statistics or a small AE adjustment cannot trigger release. Manual
exposure still supplies the same fixed record on every frame.

The first version (image prefix `2062a4a4`) sometimes stopped correcting
with the bright mean still at 161 or 177. The revised guard permits two
follow-up corrections in the same direction, each requiring a ratio of at
least 1.25 between larger and smaller exposure. A reversal, a small proposal
or missing statistics cancels the follow-up. Run `mise run baremetal:camera:hold`
to check the state machine.

Image `a990d998fedec20eedb186bd5f58b28595bb3393ebc33693a7a312c6fa205e03`
ran two 196-frame address captures per pair, alternating the panel light
every two seconds from 255, with `--meter`. Count extremes as sampled
central mean Y below 50 or above 170 after the first three frames. Measure
recovery from the first extreme sample to the first mean in 65–145. These
are observed sample times and exclude the unknown panel-to-camera delay.

| Alternation | Prior extremes / 197 | Revised extremes / 193 | Matches / 196 | To dim | To bright |
| --- | ---: | ---: | ---: | ---: | ---: |
| 255 ↔ 40 | 116 | 11, 12 | 193, 193 | 133–161 ms | 333–366 ms |
| 255 ↔ 16 | 82 | 14, 13 | 175, 180 | 243–249 ms | 447–457 ms |

The revised bright plateaus had median central means of 126–127. The price
of correcting exposure was 10 or 15 total sensor submissions including
startup, with tail rates of 27.71 and 25.53–25.98 attempts/s respectively.

A separate manual 408-line, gain 144 run held exactly one submission across
190 frames at 255 ↔ 40. All 190 matched at 30.00 attempts/s in the tail.
At constant light, 100 animated samples each at 24, 40 and 255 gave 53, 98
and 83 matches with 21.00, 30.01 and 29.81 attempts/s respectively. The
animation changes during exposure, so attempt rate and match rate differ.

## First preview frame and repeated openings

The live path already checks ISP and memory-interface completion, error
status and a change from the DMA fill pattern before marking first ISP.
Preparing preview then consumes statistics without replacing NV12. Skip
the second exhaustive count over those same 460800 bytes. Keep the metadata
writes and barrier for every statistics block, but skip the diagnostic
dump and word count during Full Pico preview. The calibrated still path
continues to validate its final output after processing subsequent frames.

With a bright public address, compare these RAM images. Both used the
same experimental tracking reader, which did not run a crop on first
frames. Each column reports a median across 20 reopens after the first
successful QR decode.

| Build | First ISP | Preview ready | First decoded | Second frame |
| --- | ---: | ---: | ---: | ---: |
| Before, `cb2f63fb` | 240.23 ms | 287.73 ms | 306 ms | 409 ms |
| After, `a2c8e733` | 240.22 ms | 258.67 ms | 277 ms | 374 ms |

All 40 first frames matched the fixture. Both runs interleaved two legacy
still captures, each returning 460800 bytes in 4.98–5.01 seconds. A cold
run comparing heap size before and after the first QR decode tripped the
heap assertion. The decoder initializes immutable lookup tables on first
use. Measure after that warmup. The repeated runs held this baseline after
every teardown. The separate persistent preview and meter gates passed.

To repeat, display the same address at gray 255, use the USB probe procedure
above with `baremetal/micropython/camera_open_gate.py` and allow 60 seconds.
Each `@@OPEN` row gives first ISP, ready and their difference in µs, then
elapsed ms through first decode and second fetch. `@@STILL` is in µs.
The gate checks the expected address digest and reports no frame contents.

## Tracking dense QR symbols

### Paired reader measurements

A temporary RAM build
`43e4b94c1f31410a990b93e2fdb04e025feed414390e3eeaad6816d9c0244188`
ran 17 alternatives on each of 26 frames per scene after six warmup
fetches. The order rotated by one per frame. Each match had to belong to
the public fixture and agree with all other matches on that frame. All
3978 attempts completed. Only counts and elapsed times were saved. This
comparison holds the input pixels constant across readers. It does not
measure live FPS or guarantee that all animation fragments were sampled.

Values are matches / mean milliseconds per attempt, including preparation
and scratch clearing. UR is the 5 symbols/s animated PSBT. UR24 fixed
used 1224 lines and gain 4100. Other cases used auto exposure. Blank
used equal gray values of zero.

| Reader | UR24 fixed | UR24 | UR20 | UR32 | UR40 | Address 14 | Address 16 | Seed 16 | Blank |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Point | 0/29 | 0/28 | 0/29 | 23/16 | 26/14 | 0/20 | 8/23 | 20/18 | 0/13 |
| 2×2 mean | 6/28 | 0/31 | 4/29 | 23/20 | 26/19 | 1/24 | 24/19 | 26/18 | 0/15 |
| Native fast | 21/48 | 24/43 | 24/48 | 23/38 | 25/31 | 0/38 | 0/46 | 0/48 | 0/44 |
| Native full | 21/56 | 24/47 | 24/53 | 23/43 | 26/34 | 0/71 | 0/79 | 0/85 | 0/79 |
| Horizontal pair | 5/27 | 0/29 | 0/30 | 23/18 | 26/17 | 1/24 | 18/20 | 26/18 | 0/15 |
| Vertical pair | 17/27 | 0/34 | 0/35 | 23/24 | 26/23 | 0/29 | 19/26 | 24/25 | 0/21 |
| Off-diagonal pair | 13/29 | 0/34 | 6/32 | 23/24 | 26/22 | 0/28 | 23/24 | 24/24 | 0/21 |
| Middle two | 11/29 | 0/34 | 4/32 | 23/23 | 26/22 | 0/28 | 23/23 | 26/22 | 0/19 |
| Global histogram | 0/21 | 0/21 | 0/20 | 6/26 | 19/20 | 0/12 | 0/12 | 0/12 | 0/12 |
| Contrast ×2 around 72 | 0/31 | 0/31 | 0/32 | 23/21 | 25/20 | 4/29 | 24/20 | 26/19 | 0/16 |
| Unsharp | 14/30 | 0/37 | 15/30 | 23/26 | 26/24 | 0/25 | 3/32 | 11/29 | 0/21 |
| Four-neighbor blur | 0/33 | 0/34 | 0/33 | 23/23 | 26/22 | 0/27 | 23/22 | 26/21 | 0/16 |
| Horizontal blur | 0/32 | 0/32 | 0/33 | 23/22 | 26/21 | 0/26 | 19/23 | 26/20 | 0/15 |
| Vertical blur | 1/33 | 0/33 | 0/33 | 23/23 | 26/22 | 0/27 | 24/22 | 26/21 | 0/16 |
| Local 11 | 18/25 | 11/25 | 5/26 | 22/24 | 24/23 | 0/17 | 0/17 | 0/18 | 0/18 |
| Local 19 | 15/28 | 1/34 | 22/24 | 22/24 | 25/23 | 10/26 | 23/23 | 23/23 | 0/18 |
| Local 29 | 0/34 | 0/34 | 0/35 | 23/23 | 25/23 | 7/30 | 23/24 | 26/22 | 0/18 |

Native uses 640×480. The remaining readers use 320×240. The contrast,
filter, global and local variants start with the 2×2 mean. For local
thresholds, mark a pixel black if its luma plus two is below the mean of
a centered square clipped to the image. Fast passes disable harder search,
inversion and downscaling. The native full pass enables the regular fallback.
No trial-only module entry points ship with the application.

A single preprocessing choice loses useful reads. Native resolution handled
the dense UR at 24, yet missed every address at 16 where averaging recovered
24. Local 19 recovered 10 matches at 14 where the native and ordinary
reduced readers together found only one. A global threshold performed
poorly even at 32. Keep the cheap first pass, then use the last successful
strategy to guide repeated attempts.

### Following a full-resolution read

The live reader uses the corners of a successful native fallback to choose
a rectangle for its next two fast attempts. Each new success recenters
the window and replenishes the two attempts. Include 10% padding on each
side based on the longer span, at least 24 pixels. Clamp to the frame and
round outward to 8-pixel boundaries. Preserve inversion by complementing
the copied pixels when the full reader recognized an inverted code.
No previous frame or decoded bytes are needed. A gap, two misses or a
new session clears the hint. The third attempt after two consecutive
misses searches the whole image. Generic callers still get the full reader.

At gray 24 the first prototype with 1/6 padding (`cb2f63fb`) matched
130/132. Median successful decode was 28 ms, compared with 69 ms in the
earlier 44/132 run. Lighting phase matters. With the smaller window and
startup changes (`018b1667dbfb70dde93827a2788367a2833c5c2402bb185c92cf0aea67580c9a`),
two 100-frame runs matched 69 and 84, at 19.77 and 20.88 tail attempts/s.
The fixed 1224/4100 case matched 87/100 versus the earlier 33/72 at
similar attempt rates. Fresh captures are independent observations.

The fixed-exposure comparison illustrates why both rates matter. At
20.87 and 20.86 attempts/s the old and new readers delivered 10.14 and
17.45 verified matches/s respectively. Their longest miss streaks were
three and one. For automatic exposure at 24, the two smaller-window runs
delivered 14.52 and 17.47 matches/s. Duplicates count toward these figures.

Moving a gray 24 UR target between horizontal offsets −200 and −56 every
1.5 s gave 88/125 verified reads. A scale 7 bright UR alternating between
−210 and −30 gave 108/125. Inserting a blank interval between positions
gave 51/125 at gray 24, including the blank intervals. White modules on
black at scale 10 gave 101/125. Alternating normal and inverted every 1.5 s
gave 99/125. These are jumps on a panel, separate from hand motion or
optical blur. Run `mise run baremetal:qr:luma` for the Thumb pixel checks
including normal and inverted crops, boundary guards and invalid windows.

The app reconstructed the public PSBT and reached seed selection in all
four tests below. The attempt column includes the graphical interface.
At gray 24 with five symbols/s the end-to-end time stayed near 4.2 s.

| Light | Symbols/s | Attempts/s | Total ms |
| ---: | ---: | ---: | ---: |
| 24 | 5 | 14.96 | 4240 |
| 20 | 5 | 13.30 | 4251 |
| 24 | 8 | 14.08 | 2528 |
| 255 | 10 | 21.13 | 1881 |

## Where a dim frame spends its time

Two instrumented RAM builds timed 96 fetches at each of four panel levels.
Discard six initial frames and take medians separately for matches and
misses. Timestamps used the board counter. No profiling entry points are
part of the firmware interface. With the 5 symbols/s PSBT, the timings
below are for successful reads. Raw wait varies with the caller, so it
is excluded from this breakdown. Do not add the medians to estimate FPS.

| Stage | Gray 255 | Gray 24 | Gray 20 |
| --- | ---: | ---: | ---: |
| ISP output and checks | 8.95 ms | 8.95 ms | 8.95 ms |
| Luma preparation, paired loads | 5.09 ms | 5.65 ms | 5.69 ms |
| Luma preparation, block copy for crops | 5.10 ms | 1.59 ms | 1.59 ms |
| ZXing after block copy | 7.60 ms | 17.16 ms | 18.72 ms |
| Scratch clearing | 0.32 ms | 0.71 ms | 0.71 ms |

Image `04b7071f` used paired loads. Image `dfeb77d0` transferred eight
words at a time with Thumb LDMIA/STMIA for normal, aligned crops. Keep the
paired loads for inverted crops and the final 8–24 bytes of a row. Use the
same block transfer for the whole native fallback on the camera. Unaligned
input retains the generic copy. The bright run used reduced luma and did
not take the crop path. The second image also copied ISP statistics before
translation and used the buffer fill experiment described below.

On separate 110-frame runs the second image gave 90 matches at gray 24,
25.32 tail attempts/s and 20.63 verified matches/s. Fixed 1224 lines and
gain 4100 at 24 gave 88 matches, 24.94 attempts/s and 19.86 matches/s.
At gray 20 there were only 51 matches with 6.40 matches/s in the tail
and a final central mean of 78. Frame integration, target transitions
and exposure settling still matter. These numbers exclude the LCD loop.

### Rejected buffer initialization change

Widening the volatile fill stores from 32 to 64 bits for the RAW, NV12
and statistics DMA regions (`63dd83d8`) moved median preview ready from
258716 to 258389 µs across 20 openings. Both groups took 277 ms through
first decode. The ARM disassembly confirmed STRD, but the small change
did not justify another initialization path. Keep the original full fills.

## Three-frame preview start

Full Pico preview now discards two initial frames and takes the third.
This gives an A/B/A sequence. Both individual periods must be 30–40 ms
and both RAW slots must show a DMA change from the initialization pattern.
Use the mean of the two complete periods for exposure timing. The first
frame after a sensor configuration change is still excluded. Later changes
retain the 80 ms settling rule. Still capture and diagnostics keep their
ten-frame startup and exact final-slot word count.

The combined test image
`cff898f236619c57512aad32f8e98ae488ad446b31e0acdc260afb0331369dc0`
also included the statistics snapshot, frame timings and row-copy changes.
On the 20-opening bright address gate, median first ISP was 206929 µs,
ready was 225061 µs (225001–225211), first verified read was 240 ms
and second fetch was 341 ms. The prior four-frame run (`018b1667`) had
240222 µs, 258716 µs, 277 ms and 374.5 ms respectively. Removing one
33.33 ms period accounts for most of the difference. All 20 first reads
matched and both intervening stills passed in about 4.99 seconds. These
are camera opening times on a running system, separate from boot and UI.

## Cached camera reads and stage timing

Use the same eight-word block copy for the reduced reader. One 640-byte
row is enough for point sampling. Copy a pair for 2×2 averaging. The
temporary 1280 bytes reuse the existing decoder buffer and are cleared
with it. The compiled Thumb checks compare the direct and row-buffered
paths at offsets 0, 1 and 4 across four input patterns. All 3686400
reduced pixels, 70 crops and 11 rejected crop inputs passed.

The feedback loop now copies the completed 13040-byte statistics block to
an aligned local buffer before translation. Both translators read from
cache. The buffer is cleared on scope exit. In the profiled gray 255 run,
median AE translation went from 693 to 221 µs and AWB translation from
523 to 47 µs. Snapshot and surrounding bookkeeping added about 438 µs.
The measured gain for these stages together was about half a millisecond.

The combined three-frame image above ran the following light sweep with
`--meter`. Decode is the median across matches. Wait, ISP and feedback
are medians over the last half in µs. The UR source ran at 5 symbols/s.

| Fixture | Light | Matches | First ms | Attempts/s | Matches/s | Decode ms | Wait µs | ISP µs | Feedback µs |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| address | 255 | 36/36 | 240 | 30.04 | 30.04 | 10.0 | 11833 | 8952 | 1528 |
| address | 96 | 36/36 | 253 | 30.04 | 30.04 | 10.0 | 11762 | 8952 | 1574 |
| address | 40 | 35/36 | 355 | 30.09 | 30.09 | 10 | 11888 | 8953 | 1598 |
| address | 24 | 34/36 | 457 | 30.04 | 30.04 | 11.0 | 10823 | 8952 | 1281 |
| address | 18 | 34/36 | 451 | 30.09 | 30.09 | 11.0 | 10820 | 8952 | 1288 |
| address | 16 | 30/36 | 457 | 30.04 | 26.5 | 11.0 | 10172 | 8953 | 1813 |
| address | 14 | 2/36 | 2317 | 13.12 | 1.54 | 11.0 | 5934 | 8952 | 1068 |
| address | 0 | 0/36 | — | 10.02 | 0.0 | — | 7542 | 8952 | 1077 |
| ur-psbt | 255 | 80/96 | 240 | 29.8 | 24.73 | 10.0 | 11881 | 8952 | 1524 |
| ur-psbt | 40 | 94/96 | 357 | 30.01 | 30.01 | 10.0 | 11788 | 8951 | 1600 |
| ur-psbt | 24 | 82/96 | 458 | 26.13 | 22.23 | 20.0 | 2094 | 8952 | 1272 |
| ur-psbt | 20 | 75/96 | 507 | 23.91 | 18.31 | 21 | 576 | 8952 | 1293 |

Bright reduced reads fell to a median 10 ms, and successful native
tracking reached 20–21 ms in the two dim UR runs. The ISP used about
8.95 ms regardless of panel level. The short RAW waits at 24 and 20
indicate that very little idle time remained between frames. Gray 14 is
still a poor operating point for the ordinary reader. Repeated full
fallbacks on blank input also limit the aiming rate.

The persistent preview, manual controls, color, flicker, meter and
repeated-opening gates passed. The C++/MicroPython changes passed the
rebuilt desktop and mobile simulator tests. Cross checks covered
camera-test, isp-test, isp-3a-test, runtime-board and full-pico-autostart.

### Application results with row transfers

On the same image a bright address routed to address verification in
647 ms. The SeedQR at 40 routed to seed finalization in 883 ms. The full
animated app reconstructed the public PSBT on all five runs and reached
seed selection. DMA completion and fixture identity were checked for
each run.

| Light | Symbols/s | App attempts/s | Total ms |
| ---: | ---: | ---: | ---: |
| 255 | 5 | 21.61 | 4179 |
| 64 | 5 | 21.61 | 4202 |
| 255 | 10 | 21.21 | 2072 |
| 24 | 8 | 17.99 | 2521 |
| 20 | 5 | 16.74 | 4242 |

In the 192-frame address transition tests, 255 ↔ 40 gave 190 matches
and 9 extreme samples, and 255 ↔ 16 gave 13 extreme samples. The bright
plateau recovered to central mean 127 in both runs. These tests used
the same hold rules and individual period checks described above.

## Very dim targets and false positives

### Threshold sweep

The [threshold sweep CSV](../../evidence/camera-threshold-sweep.csv)
records 4256 attempts on the same RAM instrumented image `04b7071f`.
For each scene, six initial fetches preceded 14 captures. On each
capture, rotate the order of 38 readers. Compare the ordinary 2×2 mean,
the native reader and 36 locally thresholded mean images. Radii were
5, 7, 9, 11, 13 and 15. Bias ran from 0 to 5. A pixel is black when
its value plus bias is strictly below the mean of the clipped square of
side 2 × radius + 1. Elapsed ms in the CSV is the aggregate across 14
attempts, including preparation and scratch clearing. The gain and line
columns bracket the run. Panel level zero represents the blank control.

For radius 9 and zero bias, there were 9/14 address matches at 14,
14/14 SeedQR matches at 14, 11/14 UR matches at 18, and 13/14 UR matches
at 20. None of the 38 methods read the address at 12. The 19×19 window
alone was an encouraging lab result.

### Rejected single-threshold reader

Image `4d3f61e7` tried that one transform in the live path at 32× gain
and above. One gray 14 SeedQR run stopped because the returned symbol
failed the expected-digest check. The gate intentionally did not retain
the returned bytes. The exact cause and reader responsible remain unknown.
The next 826 frames across SeedQR, address and animated UR stayed within
the expected sets. A separate diagnostic (`312daa84`) recorded reader type,
format and polarity across 2560 more frames, giving 1906 matches and 654
misses. It did not reproduce the mismatch. These repeats cannot clear the
original failure. Do not rely on a single locally thresholded result.

### Requiring two matching results

The revised Full Pico reader uses the alternative at gain code 6144
(48×) or higher. This confines extra work to the very noisy range.
On a failed ordinary reduced scan with full search allowed, compare two
different thresholds on the same 2×2-binned pixels. The first uses
19×19 with bias 0. The second uses 21×21 with bias 1. Restrict both
passes to standard Model 2 QR. A result needs two valid decodes with
identical payload bytes. A failed confirmation leaves the existing
full-frame search available. After a match, two fast attempts can use
the same method, still requiring agreement. A session stores only the
method hint and any tracking geometry. The two passes share one frame,
so agreement is a consistency check. It cannot authenticate a payload.

Test image `1b9576dca24974342e6bfb4dc512a5d4560781ed01747156085521feb62903c7`.
All twelve fixed-position runs completed without an unexpected symbol.
The 1564 attempts include 1134 matches, duplicates and a blank control.
The UR fixture ran at 5 symbols/s. At 14 the ordinary address reader
previously yielded 2/36. The new gate yielded 90/160 but still took
1.82 seconds to get its first match.

| Fixture | Light | Matches | First ms | Tail attempts/s | Tail matches/s | Longest miss run |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| address | 16 | 83/96 | 452 | 30.01 | 25.54 | 2 |
| address | 14 | 90/160 | 1823 | 18.41 | 11.66 | 13 |
| seedqr | 16 | 93/96 | 457 | 29.99 | 29.99 | 2 |
| seedqr | 14 | 218/256 | 716 | 17.99 | 17.0 | 4 |
| seedqr | 14 | 242/320 | 584 | 19.18 | 15.2 | 4 |
| seedqr | 13 | 26/96 | 2063 | 12.78 | 3.54 | 14 |
| ur-psbt | 255 | 84/100 | 240 | 30.01 | 25.11 | 1 |
| ur-psbt | 40 | 86/100 | 356 | 29.79 | 26.14 | 1 |
| ur-psbt | 24 | 91/110 | 357 | 25.29 | 20.61 | 2 |
| ur-psbt | 20 | 79/110 | 511 | 23.91 | 18.16 | 2 |
| ur-psbt | 18 | 42/72 | 507 | 19.51 | 11.15 | 3 |
| blank | 0 | 0/48 | — | 7.58 | 0.0 | 48 |

At gray 14 the moving SeedQR test alternated offsets −200 and −56
every 1.5 seconds and managed 51/160. There were gaps of up to 1.87 s
between reads. Holding the target centered still matters. Alternating
the light from 255 to 14 every two seconds gave 163/192 with no gap over
350 ms between successful reads. Both tests used the same public seed.

All eight application routes passed. The address took 898 ms at 14
and 555 ms at 255. The SeedQR took 1945 ms at 13, 1184 ms at 14 and
878 ms at 40. Animated UR reconstruction took 4309 ms at 20 (5 symbols/s),
2847 ms at 24 (8 symbols/s) and 2147 ms at 255 (10 symbols/s).

The Thumb test compared 614400 thresholded pixels to an independent
integral-image implementation, including clipped borders and guards.
A temporary host stub exercised conflicting bytes, missing second reads,
errors, native fallback and matching pairs. The physical gate checked
each returned symbol against the expected public set. This controlled
test cannot rule out misreads under other lighting or with other payloads.

## Interrupt and reopen

Use the development USB console only. This test interrupts the foreground
app. Pass an exact serial if the board differs from the default DUT1.

```sh
mise run baremetal:camera:preview:interrupt:gate -- --serial "$PICO_SERIAL" --delay-ms 120
```

On image `1b9576dc`, delays of 0, 120, 430 and 1100 ms from receiving
the ready marker each produced KeyboardInterrupt, closed preview status
`(False, 0)` and a return to baseline native heap usage. USB buffering
means these delays do not establish the exact instruction interrupted.
Immediately afterward the 20-opening address gate passed, with median
ready time 225188 µs and two interleaved stills in 4.99 and 5.05 seconds.

## Aiming in deep shade

On 2027-01-01 the full Pico ran RAM image
`fcecb3d8ca8d3cd1bf5fa7ad93210f3141511d4fddba378a3c2639f6c95d7155`.
Rebuilding gave the same unwrapped `hello.bin` SHA-256
`75a1fc8e2e379fc25cced1e4571377ed5a59f81393dee2296f05bd23033e40eb`.
The download wrapper changed at the timestamp and trailer.

At 64× gain or higher, a complete miss now buys two attempts at reduced
resolution before another full search. A frame gap, decoder error, gain
recovery or teardown cancels this search budget. An ordinary success
still starts the existing tracking budget. General `qr.decode` calls
keep full fallback. A host stub checked 194 live-reader decisions.

With the panel black the steady rate rose from 7.58 to 14.82 attempts/s.
After 12 warmup frames, 24 of 72 attempts took over 50 ms. The camera
made no detections on black or on the address at gray 12.

| Public target | Panel gray | Matches/attempts | First match (ms) | Steady attempts/s |
| --- | ---: | ---: | ---: | ---: |
| Blank | 0 | 0/84 | — | 14.82 |
| Address | 12 | 0/84 | — | 16.08 |
| Address | 14 | 38/84 | 760 | 18.05 |
| Address | 16 | 68/84 | 451 | 29.99 |
| SeedQR | 13 | 33/100 | 1225 | 13.69 |
| SeedQR | 14 | 134/160 | 494 | 17.37 |
| Animated UR, 5 symbols/s | 24 | 73/96 | 357 | 24.75 |
| Animated UR, 5 symbols/s | 40 | 90/96 | 356 | 30.01 |
| Animated UR, 5 symbols/s | 255 | 88/96 | 240 | 29.77 |

Alternating the address and a black screen every 1.8 seconds produced
gaps between matches of 1901 ms twice at gray 24 and 1942–1975 ms three
times at 255. The gaps include the black interval and sampling on both
sides. The panel and sensor clocks were independent. Reversing animated
UR polarity every 1.5 seconds gave 111/128 matches.

All seven application checks passed. The address at 255 took 559 ms and
SeedQR at 14 took 987 ms. Animated UR at 5 symbols/s took 4252, 4235 and
4213 ms at 255, 64 and 20 respectively. It took 2102 ms at 255 with
10 symbols/s and 2736 ms at 24 with 8 symbols/s.

## Animated source rate

Start at **10 symbols/s** for variable light on this rig. At full panel
brightness 15 was slightly faster. Requesting 20 increased the wait and
the spread between runs. These small samples do not establish a universal
optimum.

[All 24 attempts in capture order](../../evidence/camera-animated-sweep.csv)
used `2154901` and the same public UR PSBT (30-byte fragments, scale 11,
offset −128). Four passes alternated forward and reverse order. The bench
helper selected the current slot from monotonic elapsed time, checked each
changed framebuffer by readback and polled every 4 ms. Panel refresh was
unsynchronized. The standalone `bench_fb.py` now also skips expired slots
and accepts rates through 20. Its timing and readback tests use a fake clock.

| Gray | Requested symbols/s | Verified | Median attempts/s | Median app ms | App ms range |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 255 | 10 | 4/4 | 21.19 | 2088 | 2073–2146 |
| 255 | 15 | 4/4 | 20.85 | 1901.5 | 1573–2235 |
| 255 | 20 | 4/4 | 17.95 | 3352.5 | 1845–9144 |
| 24 | 10 | 4/4 | 15.17 | 2822.5 | 2384–2907 |
| 24 | 15 | 3/4 | 17.28 | 2345 | 2015–2353 |
| 24 | 20 | 2/4 | 12.99 | 6602.5 | 2982–10223 |

Timing columns include only successful runs. Each passed the public
transaction digest prefix, input/output counts, completed scan, seed
selection route, serial completion and LCD DMA checks. Attempts/s uses
the first and last attempt timestamps. Total time includes camera startup
and routing. A repeated symbol can increase attempts without advancing
the transaction.

At gray 24 one run each at 15 and 20 exceeded the 12-second console
limit. A separate 20-symbol/s run raised `QR Fragment Unexpected Type Change`
during assembly. The failing frame and reader branch were not recorded.
This is a second reason to investigate unexpected symbols, even with the
two-threshold check. Only the alternate threshold path requires two reads.

## Recovering from an unrelated frame

RAM image `5acc87f46b49240435f28b0a10c4250ab702f703b306e1b26b4a195b614593b2`
adds a camera-only check in the generated application port. Once a UR
PSBT scan has started, a frame without the case-insensitive
`UR:CRYPTO-PSBT/` prefix counts as a miss. It cannot change the active
type, displace the last accepted fragment or advance reconstruction.
Matching prefixes still go through the existing parser and validation.
Direct `add_data` still rejects changes in type. This does not protect
the first frame or diagnose why an unrelated symbol appeared.

In a controlled test the live camera read the first public UR fragment.
The test then substituted `SHIELDSIGNER TEXT QR 1` for exactly one
extraction result before returning to live reads. At gray 255 and
10 symbols/s the application reconstructed the expected public PSBT
(digest prefix `866d61b13e2a65d7`) and reached seed selection in 2246 ms.
The injection marker, 31 attempts, 12 LCD paints and completed transfers
were checked. This tests recovery independently of the optical cause.
A host test also inserts an unrelated UR type into a real multipart
decoder, checks exact reassembly and checks that direct input still raises.

### Earlier RAM retest on 2027-01-01

Firmware source `c2b3405` ran 11 application checks including the
injection above. The address at 255 took 555 ms and SeedQR at 14 took
1346 ms. The eight ordinary UR PSBT trials are listed below. The earlier
24-run sweep is separate.

| Panel gray | 10 symbols/s | 15 symbols/s | 20 symbols/s |
| ---: | ---: | ---: | ---: |
| 255 | 2513 ms | 1580 ms | 2338 ms |
| 24 | 2344 ms | 2505 ms, timeout | 8650 ms, 5943 ms |

The timeout means no completion marker within 12 seconds. No type-change
exception occurred in this set. The next 20-symbol/s scan completed
normally. The Pico returned to the interactive application, stayed in
the foreground for seven seconds and the touch menu resumed on the host.
No persistent install was performed.

For follow-up, use public moving UR targets at gray 24. Count which
reader returned each symbol, its format, polarity, gain, shutter and
whether its digest belongs to the expected set. Keep this probe separate
from normal scans and avoid logging payloads or pixels. Compare missed
fragments across repeated sweeps at 10, 15 and 20 symbols/s. Repeat at
different distances and ambient light before changing defaults.

Host validation included 183 bare-metal tests, 3 exposure hold tests,
the Thumb pixel and guard checks and 9050 numerical comparisons against
the ARM reference with no mismatches. Browser checks covered desktop
and mobile layouts, camera capture, UR reconstruction and the public
testnet signing fixture. The hardware results cover one reworked unit.

## Delayed scan timing

On the Full Pico, ScanPreview makes at most one timing request after
two seconds, at the first incomplete status with positive progress.
A complete or invalid frame leaves the loop before posting status.
The native camera accepts only automatic exposure at 24× to below
48× gain (codes 3072 through 6143). It returns false for other active
settings or an already adjusted preview. Manual operation, the initial
aiming view, entropy capture and still photography need no timing request.
The browser and other camera backends can omit this optional method.

The [SC3336 driver](../../src/camera/sc3336.rs) changes the linear mode's
vertical total from 0x0550 to 0x0580. Both totals share the high byte.
A single write to 0x320f adds 48 lines of blanking. The driver reads
both 0x320e and 0x320f back. An I²C error or mismatch stops preview.
Exposure stays limited to 1352 lines. The AE timebase, line duration
and gain setting are unchanged by this operation. The next preview
initializes and checks 1360 lines again.

The meter reports the programmed interval immediately after readback.
A buffered image can still belong to the preceding interval. Compare
wall-clock gaps after settling. The [timing gate](../../micropython/camera_scan_timing_gate.py)
expects a stationary public address at gray 24 and calibrated exposure.
It checks an inactive call, manual gain 3840, automatic adjustment, an
ignored repeat and a new manual session. On the reworked unit the meter
went from 33333 to 34509 µs. All 32 steady intervals fell between 30
and 40 ms and averaged 34500 µs. See [paired ScanView trials](optical-sweep.md#adjusting-the-interval-during-a-long-scan)
for actual application results.
