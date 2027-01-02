# Which ISP32 settings affect the Full Pico preview?

The first test for an ISP tuning change is whether the same RAW input
produces a different image. On this unit, gamma, color correction,
Bayer denoising, the color space matrix and color processing all
changed the 640×480 preview. Sharpening and Y-channel noise reduction
also changed the image [when chroma noise reduction was enabled](#enabling-all-three-filters).
With chroma filtering off, the same presets produced identical previews.

All controls here are experiments on the measured SC3336 mode. The
temporary images use `4fec566` as their base. The comparison harness
and register overrides stay out of the scanner. The regular image has
[session-only color and Bayer controls](../app/camera-performance.md#session-only-color-controls)
and an optional [RAWAF meter](../../../reverse-engineering/rkaiq/FOCUS.md).

## Why a live animation alone gives a misleading result

The [first 27 trials](../../evidence/camera-isp-sharp.csv) used the
[shutter test scene](../app/optical-sweep.md#separating-shutter-time-and-gain).
Each trial ran for 96 attempts with the public UR deck, gray 24,
eight-pixel modules and 20 symbols/s. The screen moved horizontally
on a 72-tick cycle or held still while symbols advanced. At 30 ms the
moving runs recovered 5–8 independent pieces. At 10 ms they recovered
9–11. All nine stationary runs recovered all 12. Host and board replay
agreed on the first possible completion of each trace.

In the 10 ms group, bypass at the two ends of the sweep gave 38 and
21 matches. A sharpening setting in the middle gave 49. Live scans
include display phase, sensor noise and white balance. Ranking the
settings on that 49 would overlook a much stronger control below.

## Replay the same sensor data

The [frozen-frame observations](../../evidence/camera-isp-frozen.csv)
cover 600 ISP passes across three builds. A public address on the
panel supplied one fresh RAW image per condition per build. The three
conditions were gray 255 at 244 lines and gain code 128, gray 24 at
1,224 lines and 3,584, and gray 24 at 408 lines and 10,752. Each series
has its own reference frame. Compare within a series and condition.

| Series | RAM download prefix | What the test changed |
| --- | --- | --- |
| First live sweep | `60d6ce954b7a7402` | Seven SHARP presets, plus bypass at each end |
| sharp | `58d0608d7b3c14df` | SHARP on a fixed input |
| ynr | `d3f9cdf6a0bdf07d` | YNR alone, paired with SHARP and two YNR control variants |
| color | `0aa0d93b2cc2fa9e` | Gamma, CCM, BAYNR, RGB to Y, CPROC |

The diagnostic used the receiver's pause at the end of the initial
three-frame capture. It kept the receiver paused and reused that
completed RAW address for every ISP readout. The ISP still ran on
each pass. It kept the initial AWB parameters and checked their gain
association. The normal frame counters, output IRQ, measurement
acknowledgements and MI error checks remained active. No camera image
left RAM.

After five initial passes the diagnostic kept the reference NV12 view
as a local copy. It compared the full Y and UV plane digests on the
board for each of four passes after a setting change. Each digit in
`equal_y` and `equal_uv` gives one comparison in time order, with 1
for equal. These are digit strings, including leading zeros. The last
pass also compared 10,528 luma samples with the reference. Use rows
100 through 379 by three and columns from `152 + y % 3` to 487 by
three. The two gradient sums use absolute horizontal differences at
one and four pixels on that output.

### SHARP and YNR

Use the pinned SC3336 `sharp_v33` and `ynr_v22` calibrations in the
Rust `numeric-fixture` commands `sharp-frames` and `ynr-frames`.
The experiment used 2304×1296 geometry, SNR mode 0, color, a forced
update, 0.01 seconds, gain vector `[ISO / 50, 1, 1]` and BLC gain 1.
The ISO labels select tables. They do not change the sensor gain.

The [SHARP packing](../../../firmware/rkaiq-rs/src/isp_sharp.rs) and
[YNR packing](../../../firmware/rkaiq-rs/src/isp_ynr.rs) give 175 and
162 bytes respectively. Start with cleared packed fields. The host
ran the pinned kernel's `isp_sharp_config` and `isp_ynr_config` from
`drivers/media/platform/rockchip/isp/isp_params_v32.c` with the full
ISP32 selector, the enable bit initially clear and a write collector.
Only the resulting register facts went to the diagnostic.

| Block | Configuration words | Range | First-frame bit at 0x404 |
| --- | ---: | --- | ---: |
| SHARP | 33 | 0x2900–0x298c | 19 |
| YNR | 38 | 0x2700–0x27fc | 23 |

The test set the first-frame bit, enabled the block at bit 0 and
cleared the first-frame bit after the first output. It checked SHARP
enable and ratio at 0x2900 and 0x2904, and YNR enable and shadow
enable at 0x2700 bits 0 and 31. The YNR variants separately set
the five filter bypass bits 1–5 or the global gain alpha field to
15. Both also selected the ISO 1600 sharpening preset.

All 192 SHARP or YNR test passes matched their reference on both
planes, including combined and repeated settings. The 48 brightness
controls in these two series changed Y every time with UV unchanged.
This rules out a stale output explaining the entire comparison. The
captured 2304×1296 mode uses the kernel's large-image setting. Its
single-device threshold is 1536 wide or 1536×896 pixels. No test
forced the smaller mode at full input size.

### Enabling all three filters

**Chroma noise reduction (CNR) made the difference on this unit.**
The [324-pass comparison](../../evidence/camera-isp-chain.csv) repeated
the frozen test with YNR, CNR and SHARP enabled together. Each of the
three scenes used one sensor capture, 27 settings and four ISP passes
per setting. The RAM download prefix was `1d7c2c5ad80a6cad`. The runner
kept all three blocks enabled while comparing bypass settings. It
tested the same ISO 1600 settings again after changing the other
presets. The previous two-block result also repeated at step 23.

The table uses the dim 30 ms image. Changed sample counts and sums
refer to the 10,528 luma samples above. The last column measures all
adjacent pairs at those sample locations, including sensor noise.

| Step | Filters contributing to Y | Preset | Changed | Largest difference | One-pixel gradient sum |
| ---: | --- | ---: | ---: | ---: | ---: |
| 0 | Reference | | 0 | 0 | 85,087 |
| 1 | YNR and SHARP | 1600 | 8,400 | 9 | 66,419 |
| 2 | SHARP | 1600 | 3,894 | 2 | 82,342 |
| 5 | YNR | 1600 | 8,178 | 8 | 68,750 |
| 6 | Both bypassed | 1600 | 0 | 0 | 85,087 |
| 15 | SHARP | 50 | 7,267 | 8 | 95,705 |
| 17 | YNR and SHARP | 12800 | 9,692 | 26 | 48,336 |
| 23 | CNR off, YNR and SHARP enabled | 1600 | 0 | 0 | 85,087 |

Steps 1–6 used the same CNR profile. Bypass SHARP with bit 1 of
0x2900. Bypass the five YNR filters with bits 1–5 of 0x2700. Keep bit
0 set for both blocks. On all three captures, bypassing both restored
the exact reference Y digest while UV still differed. Zeroing just
the CNR global alpha at 0x2824 bits 20–30 in steps 7–10 gave the
same four Y groups and a different UV group. At step 23, after
switching off CNR, both planes returned to their reference digests
on the second pass with YNR and SHARP still enabled. This identifies a
dependency in this configuration. It does not establish the internal
wiring or which combinations work across all ISP32 modes.

The `equal_y` and `equal_uv` columns compare full plane digests on each
pass. The fourth pass also records sample measurements and groups
images within that scene using 48-bit prefixes of the plane digests.
Group 1 is the opening reference. The ISO number selects a calibration
table. It does not indicate the physical exposure. `sharp_ratio` is
the whole word at 0x2904. In steps 11–12 the top byte was set to 64.
Disabled control fields can retain values from preceding settings.

#### A register read can report the previous bypass

When changing a running YNR block, keep the desired control word
locally. In steps 2–5 of each scene, bits 1–5 read immediately after
each write still showed the old bypass on **12 of 12 switches**.
After the first frame they showed the requested bits on all 12.
The corresponding output can take another pass to change. Step 6
matched the original luma on passes 2–4. The first pass still differed.

An earlier diagnostic wrote the calibrated word, read it back and
then used that value as the basis of a second write. Once it had set
the bypass bits, it unintentionally carried them into subsequent
comparisons. Discard those scores. The measured sequence above writes
the desired flags directly, then checks active state on later frames.
Several other exploratory transitions, including a switch from YNR
alone to CNR alone, returned preview I/O errors. Those tests were
excluded. Keep experimental switching out of the normal camera.

#### Reproduce the register values

Run `mise run camera:rust:filter-trace` with a little-endian host, a C11
compiler, the pinned SDK in `baremetal/.tools/kernel-reference` and the
SC3336 calibration in `baremetal/.tools/sc3336-iq.json`. The
[host check](../../../reverse-engineering/rkaiq/scripts/filter-trace.py)
uses the Rust calibration and parameter converters for all three
blocks. It reads the kernel's configuration functions from Git object
`0b5c1f30ca6333b7ec5af70d26511da9ef8d39af` into a temporary host
executable. No vendor implementation is linked into the firmware.
Use `-- --output /tmp/filter-words.json` to save checked numeric pairs
in a new file.

The seven presets are 50, 200, 800, 1600, 3200, 6400 and 12800.
The check compares all 616 configuration words in write order against
the digest of the tables used on the bench. This covers 38 YNR, 17
CNR and 33 SHARP words per preset. For CNR, use the enabled branch of
`isp_cnr_config` with the external GAIN module disabled. That selects
global gain compensation. For YNR and SHARP, the tables precede the
separate enable writes described above. The first-frame bits in
0x404 are 23, 26 and 19 for YNR, CNR and SHARP respectively. The check
is independent of the live shadow registers.

#### Reading the YNR brightness map

The driver's luma path in `capture.c` and `capture_v32.c` uses one
8-bit value per 32×32 input region in large-image mode. Round width up
to a multiple of four, giving 72×41 here. After frame completion,
check the active YNR bit at 0x2700 bit 31. Write 1 to 0x690, poll bit
31 up to eight times and read 738 little-endian words from 0x694
only if ready. All 66 fourth passes with the three modules active
returned ready on the first poll. Reading and summarizing 2,952 bytes
took a median of 186 µs, included in `isp_us`.

A successful read alone does not prove alignment with the preview.
On the same held input, bypassing the YNR filters changed the map
summary across repeats. The diagnostic stores only sums, minima,
maxima and horizontal differences. The center is columns 26–45 and
rows 14–25. The corner is columns 0–11 and rows 0–7. A zero poll count
indicates no read. Keep this separate from both exposure metering and
the frame-associated RAWAF statistics.

### Which frame does the brightness map represent?

The [alignment trials](../../evidence/camera-isp-map.csv) used six
independent captures of a public address at four positions and two
panel levels, using 13 pixels per module. The preview stayed
byte-identical with YNR active alone
and CNR off. Bit 24 at 0x2700 (`ISP3X_YNR_THUMB_MIX_CUR_EN`) changed
the brightness map. With this bit set, all 18 comparisons had their
best match at zero offset. The correlations were 0.9872–0.9943.
With it clear and YNR filters active, the median correlation was
−0.1353.

For each setting take six passes on a held input, check the last
two maps agree, and compare the sixth with a reference made on the
device. For column `x`, average pixels between the two rounded
boundaries `x × 640 / 72` and `(x + 1) × 640 / 72`, excluding the
right boundary. For row `y` use the corresponding boundaries
`y × 32 × 480 / 1296` clipped to 480, sampling every second row.
Round each average to the nearest integer. Compare all 2,952 cells
by mean absolute difference and Pearson correlation. The optional
offset check searches cyclic shifts of the flattened map using the
reference deviation at every 29th cell starting at index 37 and
stopping 37 cells before the end. The CSV records both the direct
comparison and the full comparison at this candidate offset.

A held image can hide a stale map. The [576 live checks](../../evidence/camera-isp-map-live.csv)
used the public UR deck at 20 symbols/s, 11-pixel modules and automatic
exposure. Leave CNR and SHARP off and use the ISO 1600 YNR preset.
After ten preview frames, set the YNR mode and allow five more frames.
Then take 98 consecutive previews, comparing each of the middle 96
maps with its preceding, current and following preview. Reverse the
order of settings on the dim run.

| Panel | Current mix | YNR bypass | Previous error | Current error | Following error |
| ---: | --- | --- | ---: | ---: | ---: |
| 255 | Off | No | 82.28 | 82.26 | 82.24 |
| 255 | On | No | 29.97 | 8.84 | 29.71 |
| 255 | On | Yes | 41.22 | 41.22 | 41.21 |
| 24 | Off | No | 62.21 | 62.19 | 62.19 |
| 24 | On | No | 14.13 | 4.78 | 13.94 |
| 24 | On | Yes | 41.74 | 41.74 | 41.76 |

The table gives mean absolute differences on a 0–255 scale. Each CSV
row contains sums over 144 cells. Use columns 21–43 and rows 10–32 in
steps of two. At each corresponding center, average six neighboring
luma samples horizontally on the center row and three rows above
and below. The two delta columns compare neighboring preview samples
with each other. `next_sample_ms` measures elapsed time when the next
preview was sampled.

With current mixing on and filter bypass clear, the current view was
closer than **both** neighbors in all 192 comparisons. The two control
settings achieved 49/192 and 54/192. All three reported the hardware
ready flag. Reading and summarizing the map took a median of 181 µs
in the successful setting. It is a promising diagnostic input for
spatial exposure tests. It is still separate from production AE.

### Positive controls and update timing

* CPROC brightness +16 changed Y on the first pass in all three
  builds. Returning to the reference restored the original image.
* Disabling gamma at 0x900 produced `1000` for Y and UV in each
  lighting condition. The first output still matched the reference.
  Compare after additional frames whenever testing a shadowed setting.
* Disabling the color correction matrix (CCM) at 0x700 changed both
  planes. The three luma coefficients at 0x570, 0x574 and 0x578
  changed Y alone. The reference weights are (38, 75, 15) divided by
  128. Single-channel tests used weight 128 for the named channel.
  The blue mix used (16, 33, 79). Monochrome variants also set CPROC
  saturation to zero. Contrast variants used code 160.
* The ISO 50 Bayer preset reproduced both reference planes. The
  stronger presets changed progressively more sampled luma values
  for the dim 30 ms capture. At ISO 1600, 5,473 samples differed by
  at most 5. At ISO 12800, 7,798 differed by at most 12. The one-pixel
  gradient sum fell from 84,351 to 78,937 at the highest tested preset.
  Smoothing can affect noise and edges together.

All [14 stationary ScanView trials](../../evidence/camera-isp-app.csv)
finished with verified payloads. These used the normal moving-symbol
deck at a fixed location, gray 24 and 20 symbols/s. They included the
ordinary path at the start and end. The panel's mean gray-24 minus
black differences before and after were 38.8 and 39.1 in Y, 13.2 and
12.7 in Cb. One successful scan per variant gives little information
about motion blur.

```sh
mise run baremetal:camera:replay -- --csv baremetal/evidence/camera-isp-sharp.csv
mise run baremetal:camera:replay -- --csv baremetal/evidence/camera-isp-app.csv
```

## Which settings recover the same blurred symbols?

The [paired QR results](../../evidence/camera-isp-paired.csv) compare 15
settings on the **same 168 captured RAW images**. Each setting gets one
independent read of every capture. The source was the gray-24 public UR
animation at 20 symbols/s. Each column below contains 42 captures. The
still column has stationary placement while the symbols keep changing.
The other columns use the 72-tick horizontal sweep. Shutter × requested
gain was equal across the three moving cases.

| Setting | Still 30 ms | Moving 30 ms | Moving 20 ms | Moving 10 ms | Overall | Added | Lost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Normal | 30 | 15 | 13 | 18 | 76 | 0 | 0 |
| Blue mix | 31 | 19 | 17 | 18 | 85 | 10 | 1 |
| CCM off | 31 | 17 | 17 | 19 | 84 | 9 | 1 |
| BAYNR ISO 3200 | 30 | 16 | 14 | 17 | 77 | 2 | 1 |
| BAYNR off | 30 | 15 | 13 | 18 | 76 | 0 | 0 |
| Blue only | 30 | 14 | 15 | 14 | 73 | 4 | 7 |
| Gamma off | 25 | 11 | 11 | 12 | 59 | 0 | 17 |

Added and lost count opposite differences against the normal result
for that exact image. Settings share a RAW image within each column.
The columns use different captures. The three batches of 14 at 20 ms
had 1, 8 and 4 normal matches. Variation between captures is large.

The blue mix has a simple interpretation. Adding the signed Cb
weights (−22, −42, 64) to the normal Y weights (38, 75, 15) gives
(16, 33, 79) before division by 128. The hardware computes the new Y
from RGB before output rounding. It leaves the UV coefficients alone.
This changes the brightness of colored objects. The monochrome version
also zeroed saturation and produced the same hit pattern. Both versions
gained five matches in each test order. Decisions based only on this
monitor risk making other spectra harder to read.

### Capture and verification

Use the color diagnostic described above. Open a new preview for
each independent capture. The three line/gain pairs were 1224/3584,
816/5376 and 408/10752. Keep Gain1 at its initial values (red 390,
blue 439 in Q8). For each capture, start with the normal path, try all
14 alternatives and repeat the normal path. Reverse the alternatives
on every other capture. Process three ISP passes per setting and
decode the last. That gives 2,520 comparisons and 168 closing checks
from 8,064 ISP passes. Each read uses `qr.decode_preview` on the 640×480
view and checks any returned bytes against the known public hashes.

The gap of three in `frame` forces the reader's
[ordinary reset on discontinuity](../../src/qr/mod.rs) before each
attempt. The opening and closing NV12 digests agreed on every capture.
So did the reader result, path, attempted readers and call count.
Whenever two settings decoded a capture they agreed on its symbol.
No source slots were skipped. The four-frame pilot used to test the
runner is excluded.

In the CSV, align the `read_trace` positions within each group, period
and exposure pair. A dot is a miss. A through X index the public deck.
The captures are deliberately spaced apart by the comparison work.
The median reader times describe isolated attempts without tracker
history. Use live application trials for throughput and message recovery.

## Do the extra reads finish more scans?

The [18 moving ScanView trials](../../evidence/camera-isp-moving.csv)
used the same color diagnostic, this time with live exposure, white
balance, LCD updates and the regular reader history. Each setting took
effect from preview open. All three settings used the normal
[delayed interval change](../app/camera-performance.md#delayed-scan-timing).

| Setting from open | Hits / attempts | Independent pieces at stop, in run order | Verified | Completion (ms) |
| --- | ---: | --- | ---: | --- |
| Normal | 138 / 700 | 8, 7, 7, 11, 8, 10 | 0/6 | |
| CCM off | 127 / 588 | 6, 10, 9, 9, 12, 12 | 2/6 | 3152, 3944 |
| Blue mix | 149 / 635 | 11, 11, 10, 12, 7, 8 | 1/6 | 1646 |

The deck needs 12 independent pieces. The blue mix produced the most
matches and the fastest single completion. Turning off CCM finished
twice despite fewer total hits. Successful scans end early, so hit
totals alone make a poor comparison. This small sample gives little
reason to change every preview.

Each of six runs tried the three settings in a different order,
covering all six permutations. Use the gray-24, 20 symbols/s,
eight-pixel deck at (−145, 10), with a ±72 pixel sine updated at
60 Hz. Its 72 ticks span one entire deck loop. This puts each symbol
back in the same part of the motion every time. Rotate the deck by
0, 2, 4, 6, 8 or 10 positions and delay launch by 200, 217, 234, 251,
268 or 285 ms respectively. The nominal budget is 6,500 ms. A pending
attempt can run past the deadline.

The pre/post field maps gave mean differences between gray 24 and
black of 39.1/38.8 in Y and 13.0/13.0 in Cb. Both maps had a maximum
black level of 61. The scanner requested the longer interval 17 times.
The 1,646 ms completion finished before the request. Register checks
confirmed the final matrix and interval. No source slot was skipped.
The host and Pico agreed on all 18 results. Host replay also checked
3,846 cyclic starts across both directions.

```sh
mise run baremetal:camera:replay -- --csv baremetal/evidence/camera-isp-moving.csv --check-orders
```

### Change settings only after a long scan

The next diagnostic (RAM prefix `2170caed5c7ff991`) kept normal color
and exposure until ScanPreview requested its existing timing change.
It accepts a partial scan after two seconds at 24× to below 48× gain.
Every accepted request raised the frame length to 1,408 lines. In the
20 ms arms it also capped the next and subsequent submissions at 816
integration lines, even during a hold. For longer requests it rounded
lines × gain / 816 to the nearest code if within range. The blue arms
changed only the three Y coefficients. The diagnostic checked the
matrix before and after the change and reported the final cap.

The [24 synchronized trials](../../evidence/camera-isp-combined.csv)
used the same deck offsets and delays as the 18 trials above. The
order of the four settings varied across runs. The pre/post Y and Cb
differences were 36.7/36.9 and 18.6/18.0 with a peak black level of
65. The color response changed between series, so compare each setting
with its own series control.

| After request | Hits / attempts after request | Pieces at stop | Verified | Completion (ms) |
| --- | ---: | --- | ---: | --- |
| Normal | 108 / 534 | 9, 9, 10, 9, 6, 10 | 0/6 | |
| 20 ms | 144 / 460 | 10, 8, 10, 12, 11, 12 | 2/6 | 3895, 6098 |
| Blue mix | 170 / 549 | 10, 9, 12, 12, 8, 12 | 3/6 | 5757, 6684, 6062 |
| Both | 131 / 390 | 12, 11, 12, 11, 11, 12 | 3/6 | 3434, 3824, 5493 |

All 24 reached the request. The columns count attempts following the
request, including any previously buffered input. The two capped arms
finished at about 43× gain, compared with about 28× in the other two.
The three incomplete combined trials recovered 11 of 12 pieces each.
Ranks varied before the intervention too. The combined arm had 4–7
pieces at the request and the ordinary arm had 3–7.

### When motion drifts relative to the deck

For a [second set of 24 trials](../../evidence/camera-isp-drift.csv)
set the period to 64 ticks and the swing to ±64 pixels. The maximum
sine speed is the same, about 377 panel pixels/s, but each symbol
moves on by 8 of 64 ticks every loop. The complete sequence now takes
576 ticks to repeat. Use odd rotations 1–11, with launch delays of
300 to 395 ms in 19 ms increments. The same four settings ran in the
reverse order of blocks from the 72-tick experiment. The measured Y
and Cb differences were 36.9/36.7 and 17.9/18.1 before and after.

| Assigned setting | Requests accepted | Verified | Completion (ms) |
| --- | ---: | ---: | --- |
| Normal | 5/6 | 5/6 | 2238, 2703, 4947, 4891, 4719 |
| 20 ms | 6/6 | 5/6 | 5393, 4883, 3841, 3748, 4652 |
| Blue mix | 5/6 | 6/6 | 4930, 4344, 2611, 4331, 2072, 3702 |
| Both | 6/6 | 5/6 | 3854, 3186, 4410, 4809, 3064 |

Two scans completed without making a request, one assigned to the
blue mix. Every failure had 11 pieces. There is little separation
here. The change from 8/24 to 21/24 across the experiments is larger
than any difference between settings within a single experiment.
The period, excursion and starting conditions all changed between
experiments. This is a reason to test motion separately before
committing to a new shutter limit or changing the color of a scan.

Both sets had zero skipped source slots. Live results and independent
host and Pico replay agreed on all 48 traces. The host also checked
5,164 and 3,326 cyclic starts respectively, including both orders.
`rank_at_request` and `post_hits` are zero when there was no request.
The final `yr`, `yg` and `yb` columns are the Y coefficients before
division by 128.

```sh
mise run baremetal:camera:replay -- --csv baremetal/evidence/camera-isp-combined.csv --check-orders
mise run baremetal:camera:replay -- --csv baremetal/evidence/camera-isp-drift.csv --check-orders
```

## Do the three filters help the reader?

A [second 168-capture comparison](../../evidence/camera-isp-chain-reads.csv)
used the same four scenes, order reversal and per-capture controls as
the first paired experiment. This time the diagnostic checked the active
YNR bypass bits after settling. The starting and ending NV12 digests,
decode results and call counts agreed for all 168 captures. The 15
profiles and a closing repeat again took 8,064 ISP passes. There
were no skipped source writes. The field maps gave mean differences
of 39.0/38.9 in Y and 12.9/12.8 in Cb before/after the test.

| Profile | Still 30 ms | Moving 30 ms | Moving 20 ms | Moving 10 ms | Total | Added | Lost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Normal | 37 | 19 | 25 | 30 | 111 | 0 | 0 |
| Blue mix | 37 | 24 | 29 | 33 | 123 | 13 | 1 |
| Blue mix with all three, ISO 1600 | 36 | 25 | 30 | 33 | 124 | 15 | 2 |
| All three, ISO 1600 | 37 | 21 | 26 | 33 | 117 | 6 | 0 |
| YNR, ISO 1600 | 37 | 20 | 25 | 33 | 115 | 4 | 0 |
| SHARP, ISO 1600 | 37 | 19 | 25 | 29 | 110 | 0 | 1 |
| Both bypassed, ISO 1600 | 37 | 19 | 25 | 30 | 111 | 0 | 0 |
| All three, ISO 50 | 37 | 20 | 25 | 32 | 114 | 3 | 0 |
| SHARP, ISO 50 | 37 | 19 | 25 | 28 | 109 | 2 | 4 |
| All three, ISO 12800 | 35 | 16 | 25 | 32 | 108 | 5 | 8 |

YNR and SHARP labels indicate which filter contributes to Y. CNR
remains active for both. The `x64` suffix sets the top byte of 0x2904
to 64. It gave the same number of reads as the corresponding ISO 1600
preset in each of the three comparisons. The fully bypassed luma
control matched every normal symbol and miss. The blue mix plus all
three filters gained two reads and lost one **relative to blue mix
alone**. The extra controls and state transitions give little benefit
here.

In this set, the normal path matched 111 symbols. In the earlier set
it matched 76. The two sets used separate sensor captures at different
times. Compare the paired differences within each, and check complete
scans before choosing settings. These results leave the regular ISP
and decoder defaults unchanged.

## Starting the filters without losing the next frame

The [transition test](../../evidence/camera-isp-transitions.csv) kept
a bright, fixed address at 244 lines and unity gain. Start a new
manual session per row, hold the same RAW input and run five passes
at each setting. A target success requires all five passes followed
by another five with the blocks disabled. In the first series, six
starts with all three off followed by all three on succeeded. Switching
from all off to CNR alone, or CNR with YNR only, timed out on the second
pass. Three more transitions with YNR previously active also stalled.

The second series tested the transition to **all three enabled** with
zero, one, two or four complete passes with all three disabled in
between. Direct transitions from YNR, YNR plus SHARP, and YNR with
current-frame mixing all timed out. The direct transition from SHARP
alone succeeded. All 12 trials with one or more intervening off passes
succeeded. The recorded fault was `isp-feedback-timeout`, the
one-second wait for frame and output completion. Each session closed
and the next preview opened without resetting the board.

This is a small diagnostic matrix. For further experiments, enable
the three from a known off state and check the actual output. A single
successful transition on this unit gives no guarantee for other
configurations.
