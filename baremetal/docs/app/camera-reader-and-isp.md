# Full Pico QR reader and ISP experiments

For the subsequent hardware experiments see [which ISP settings change
the actual preview](../hardware/isp-paths.md) and [when the sensor
applies a new exposure](../hardware/sc3336-response.md).

## Daytime baseline on 2027-01-01

One reworked Full Pico, SC3336, public fixtures, RAM only. The testbed and
probe protocol are in [camera performance](camera-performance.md). Gray is
a requested panel value, not illuminance. This session had a different
ambient background from the earlier measurements. The previous firmware
(`5acc87f4`) still read the bright address in 240 ms, but read the address
at 16 on 0/80 frames, compared with 68/84 overnight. At 20 it missed all
80 address attempts and all 124 animated UR attempts. Do not compare
low-light changes across sessions without rerunning the baseline.

The panel sweep gave 47/48 at 28 and 46/48 at 24 for the address. At 20,
contrast 160, 200 and 240 each gave 0/48. Changing the auto-exposure
target to 52 gave 5/48 and targets of 85, 130 and 160 gave 0/48. Increasing
global exposure or contrast alone did not give a reliable solution.

## Moving the reader into Rust

[Reader implementation and telemetry](../../qr/README.md). The camera,
application and pinned ZXing decoding algorithms stayed fixed for this
comparison. The application still receives bytes or a miss. Fast attempts
use one call through the new adapter. The full search can issue up to four,
including both local thresholds at high gain. The private scratch buffer
is initialized as needed and cleared on exit.

The first Rust build `76c9a957` passed 20 preview reopenings with median
225047 µs ready and 240 ms first verified address. It passed both
interleaved still captures, the QR fixtures including rotation and
inversion, the meter and all seven application routes. At 255, the
address took 558 ms. At 24, SeedQR took 986 ms. The animated UR PSBT
completed at 255 in 2107 and 1603 ms (10 and 15 symbols/s), and at
24 in 2836, 2641 and 2982 ms (10, 15 and 20 symbols/s). These are
single app runs with the public digest and routing checks.

| Target | Gray | Matches | Steady attempts/s | Median reader µs on hit | Other scan µs on hit |
| --- | ---: | ---: | ---: | ---: | ---: |
| Address | 255 | 60/60 | 29.99 | 7603.5 | 1582.5 |
| Address | 24 | 62/70 | 30.01 | 7289 | 3223.5 |
| SeedQR | 24 | 54/56 | 29.97 | 7004 | 3238.5 |
| UR at 10 symbols/s | 24 | 76/124 | 29.99 | 7808 | 3238.5 |
| UR at 15 symbols/s | 24 | 114/124 | 30.00 | 7789 | 3298 |
| UR at 20 symbols/s | 24 | 51/124 | 30.20 | 7864 | 3222 |

Matches include duplicates. Steady attempts use the second half of the
probe. Other scan time includes preparation and wiping. At 20 the address
still had 0/60 matches. Median miss time there was 75.3 ms in reader
calls and 6.1 ms elsewhere in the scan. The ISP itself took about 9 ms.

ZXing reports standard model variants under the QRCode family. The first
instrumented image recorded those as zero. Image
`cabbaf91699c7b37286cf408bc26df814fde0eb70b4666dac9dd03042fc98a22`
corrected the diagnostic classification. All successful symbols were
reported as standard QR across 44/44 bright address matches, 50/70 bright
animated matches and 57/60 SeedQR matches at 24. These trials used 10
symbols/s for UR. The bright address median was 7597 µs in ZXing and
1607 µs in the rest of the reader.

The corrected build also passed the generic QR fixtures and all four
application checks. The address took 558 ms, SeedQR 987 ms, and animated
UR at 10 symbols/s took 2140 ms at 255 and 2674 ms at 24.

## SC3336 spatial Bayer denoising

The startup replay leaves the ISP32 Bayer 2D noise reducer enabled at
its ISO 50 values. Full Pico preview can now select a fixed calibration
with `camera.start_preview(bayer_nr_iso=1600)` or the optical probe's
`--bayer-nr-iso 1600`. Valid indices are 50 times powers of two through
51200. The number selects a denoising table. It does not set sensor gain,
integration time or a photographic ISO. Omission keeps the replay, and
`camera.meter()['bayer_nr_iso']` reports 0 in that case. There is no
temporal denoising, extra DMA allocation or change to still capture.

[Table generation](../../bayer_tables.rs) reuses the Rust calibration
model and the pinned SC3336 normal linear LSNR profile. It follows the
SDK's `isp_baynr_config` packing in `isp_params_v32.c`. The build checks
all 38 ISO 50 words, both writes to the enable register and the addresses
of every possible difference. Only Gaussian guidance, bilateral thresholds
and weight, sigma Y and gain Y may change. The profile is set before
streaming ISP frames. Automatic per-frame switching remains off.

The first strict readback test failed even at ISO 50. In a temporary
instrumented image (`f7884d39`), all 11 profiles read back bit 31 set
in CTRL after the first frame. The final six gain words at 0x3a80–0x3a94
always returned zero. The other 31 words matched, including the two gain
words at 0x3a78 and 0x3a7c. We retain the reference writes, mask only
CTRL bit 31 and check the first 32 words. The optical results cannot
establish whether the last six words have an effect on this silicon.
`mise run baremetal:camera:bayer` checks profile bounds, enable order and
every single-bit error in the readable portion using synthetic rows.
[The board gate](../../micropython/camera_bayer_gate.py) exercises all
11 real rows between two default sessions, checks manual controls and
rejects nine invalid indices.

In that instrumented sweep, bright addresses gave 16/16 on each of replay,
50, 1600 and 3200. At gray 20 all eight settings missed the address
(32 frames each) and the 5-symbol/s UR PSBT (48 frames each). At 16
they also missed SeedQR (32 frames each). At 24 the same animated
fixture at 15 symbols/s gave the following matches in acquisition order.

| Bayer preset | 12800 | 6400 | 3200 | 1600 | 800 | 400 | 50 | Replay |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Matches of 48 | 44 | 42 | 43 | 22 | 34 | 24 | 28 | 31 |

These are single runs with varying camera and display phase. At 20 even
the best preset failed to restore a readable signal for the existing
reader. Keep the fixed control for repeatable experiments.

Corrected RAM image
`0bc121a7c5966156d87ebf06280d45e65d0cf9732081dc50d6e71d7cb72531ac`
passed the board gate, meter, manual controls, 20 preview reopenings
(median 224927 µs ready, 240 ms to first address) and both interleaved
stills. The default app paths passed for the address at 255 (557 ms),
SeedQR at 24 (987 ms) and the 10-symbol/s UR PSBT at 24 (3416 ms).

## SC3336 control bus

The pinned Linux SDK's `arch/arm/boot/dts/rv1103-luckfox-pico-ipc.dtsi`
requests 400 kHz for I2C4 with the SC3336 at 0x30. The controller uses
the RK3399-compatible v1 timing calculation in
`drivers/i2c/busses/i2c-rk3x.c`. With the existing 24 MHz parent and
300 ns rise and fall allowances from `drivers/i2c/i2c-core-base.c`,
round 1300 + 300 ns low and 600 + 300 ns high up to 5 and 3 groups of
eight clocks. CLKDIV is 0x00020004, giving 375000 Hz. SDA configuration
3 encodes as 2 in bits 9–8, with both START and STOP encoded as 0.
The [driver](../../src/i2c.rs) applies the tuning to each START.
`camera.meter()['sensor_i2c_hz']` reports the divider's nominal rate.
There was no oscilloscope measurement of the waveform.

The first identification stays at 100 kHz. Only Full Pico preview
checks ID again at 375 kHz. If setup fails it restores the original
divider, checks identity and restarts configuration from sensor reset
once. Live control errors still propagate. The mode table, exposure
and gain readbacks, 24 MHz sensor MCLK in the receiver, frame timing,
80 ms control settling, RAW slot checks and still path are unchanged.

| 20 openings, medians | First ISP µs | Ready µs | First address ms | Second fetch ms |
| --- | ---: | ---: | ---: | ---: |
| 100 kHz, `0bc121a7` | 206941.5 | 224927 | 240 | 341 |
| 375 kHz, `3ebbe227` | 163212 | 180551.5 | 191 | 297 |

Image `3ebbe227232c0a0ae4b3848290dbc1dc9f272dbfdd47e45a8d1630e8795162d5`
reported 375000 in all six meter samples. The 20 bright first reads
matched, the heap returned to baseline, and stills after openings 6 and
20 took 4991133 and 4992250 µs. The Bayer, meter, manual, flicker, color,
persistent preview and native QR gates passed. The app read the address
at 255 in 509 ms and SeedQR at 24 in 938 ms. UR PSBT completed in 1566 ms
at 255 and 15 symbols/s and in 2126 ms at 24 and 10 symbols/s. The
sustained sensor cadence is still about 30 frames/s.

The temporary `e584d832` build forced the fast configuration check to
fail after the real sensor sequence had succeeded. The retry reset and
configured the sensor at 100 kHz, reported that divider, and produced
frames. This checks the software recovery path on a working camera.
There was no physical bus fault or test of marginal wiring.

### Preparing calibration during wakeup

Full Pico preview decodes the pinned feedback JSON once during the
20 ms sensor wakeup. The board timer still enforces the entire delay
before I²C. No sensor configuration, timing estimates, frame access or
exposure decisions move into that interval. Rust passes the value by
ownership to the new session, so a failed open drops it automatically.

RAM image `d4415c9f2008834f41045999999218b64a085af7f9d543992d0de50450e6c626`
gave median first ISP 163215.5 µs, ready 177618.5 µs, first verified
address 188 ms and second fetch 297 ms. It saved another 2933 µs of
ready time against the bus change alone. All 20 first reads, heap
checks and both still captures passed.

## Tracking the reduced plane and recovering dim targets

The first tracking-only experiment `c9a2be93` cropped the reduced plane
around the preceding QR corners. In a bright 10-symbol/s UR run, both
versions read 108/108. Median decoder time on matches fell from 7598 to
6562 µs. The bright address stayed at 64/64 and fell from 7619 to
6631 µs. The SeedQR at 24 gave 61/64 then 60/64, with preparation and
clearing down from 3301 to 2035 µs. In a 1.1 s alternating offset test
(−200 and −56), the address gave 94 then 93 matches of 144, and animated
UR at 24 gave 63 then 64. This excludes app rendering.

Tracking alone still stalled at 24 and 15 symbols/s. One probe fell
from 102/108 to 5/108 and the 14 s app attempt timed out. Its last four
misses each searched the complete reduced and native planes, taking
105–108 ms. After two tracked misses the crop had already expired. The
sensor delivered nearly the same gain and brightness in both tests.
A slow search can repeatedly sample the same part of a display update.
The timing supports this possibility without establishing the cause.

### Same-frame comparisons

RAM-only instrument `e584d832` rotated 35 methods on each of 13
captures in eight scenes. It tested ordinary binned and native reads,
several clipped local averages, 3×3 smoothing and centered local
contrast expansion. A second sweep rotated 19 methods per frame on 22
frames in eight scenes. Camera startup discarded eight warmup frames.
The stationary camera saw a public address, SeedQR, rotating UR PSBT
at 5 symbols/s, or a blank screen. Each result was compared against the
public payload digests on the board. No unexpected symbol was observed
in either sweep. The test-only interface was removed.

The smoother uses separable weights [1, 2, 1] with one final rounding
and preserves the border. Threshold a pixel as black when its luma plus
a signed bias is less than the mean of a clipped square. The fine pair
uses radius 7 with bias −1 and radius 8 with bias 0. The wide pair uses
radius 9 with bias −1 and radius 10 with bias 0. In the second sweep at
20, the unfiltered reduced reader had no successes. Both fine thresholds
read the expected public UR on 11/22 frames, and both wide thresholds
read the address on 12/22. Repeating with Bayer preset 3200 gave 11/22
and 3/22. We kept the original ISP preset. These intersections informed
the choice of methods. The live code also requires identical bytes from
both passes on the very same frame.

### Live results

Image `1dc1a92fdd74e763a0d17e65aaec84da8dbf7c65898f59e9514b62fc83f0e9e6`
combines reduced tracking, the paired filters and the bounded retry
schedule in the [reader notes](../../qr/README.md). Only the live path
uses this schedule. At 24× gain and above the native search is available
once per five continuous misses. A hit reinstates the usual two-retry
limit. This trades a delay for some codes needing full resolution for
more frequent attempts on new frames.

| Target | Gray | Matches | Steady attempts/s | Steady matches/s |
| --- | ---: | ---: | ---: | ---: |
| Blank | 0 | 0/82 | 21.44 | 0 |
| Address | 255 | 48/48 | 30.03 | 30.03 |
| Address | 20 | 55/84 | 23.75 | 17.96 |
| SeedQR | 16 | 41/80 | 23.37 | 13.18 |
| SeedQR | 14 | 4/72 | 20.17 | 0.58 |
| UR at 5 symbols/s | 20 | 50/106 | 21.09 | 8.11 |
| UR at 10 symbols/s | 22 | 66/106 | 29.48 | 18.71 |
| UR at 15 symbols/s | 24 | 44/106 | 30.01 | 15.00 |
| UR at 15 symbols/s | 255 | 80/80 | 30.00 | 30.00 |

Each match at address 20, SeedQR 16 and UR 20 used the paired reader.
The unmodified daytime baseline had missed all 80 address and 124 UR
attempts at 20. Repeated fragments count as matches. Use the full app
to check reconstruction and the selected view. At 20 the address took
2503 ms and UR at 5 symbols/s took 9291 ms. SeedQR at 16 took 1093 ms.
UR at 22 and 10 symbols/s took 2743 ms. At 15 symbols/s it took
4573 ms at 24 and 2826 ms at 255. The app attempted 15.09 scans/s
during the 20 run and 20.95 scans/s at 24. Throughput varies with
screen phase, rendering and fragment handling.

`mise run baremetal:qr:luma` compares the ARM result to independent
scalar references. It caught a full-frame scratch split on cropped
thresholds before board testing. The corrected code passed 48 reductions,
70 native crops, 16 tracked reductions and 1976016 thresholded pixels,
including signed bias, bottom and right edges, odd heights, unaligned
sources and sentinel checks. The host schedule tests cover motion,
disagreement, stale geometry, two misses and the five-frame search.

At 24 and 15 symbols/s three repeats gave 55, 65 and 50 matches out
of 108, with two more successful app reconstructions in 3844 and
3262 ms. This is still a demanding target. The fixture can line up
favorably enough to give many more matches, as in the earlier 102/108
baseline, and the counts are sensitive to the starting phase.

### Rejecting unconfirmed Micro QR candidates

A separate moving UR test on `1dc1a92f` stopped at frame 7 on a digest
mismatch. The telemetry was path 4 (native), mask 13, three calls,
format 2 (Micro QR), gain code 3086 and 94907 µs in the scan. The panel
only displayed standard QR. No unexpected bytes or pixels were recorded.
Another 720 motion frames using the instrumented timing build did not
reproduce the mismatch. One diagnostic point cannot establish its cause.

RAM image `5e9a1ebfd1dbb580d25b7d111735c986a207015247773656d48cb7ed47756475`
requires a global-histogram reread for live Micro and rectangular Micro
candidates. Both the format and all bytes must match. Standard QR still
uses the original reader options. Rust controls this policy, the adapter
selects a stock binarizer, and ZXing sources are unchanged. The extra
scratch is wiped at the end of the call. Generic QR decoding keeps its
original behavior. The host tests inject misses, differing formats,
different lengths and same-length wrong bytes. The change can trade
sensitivity for selectivity on unevenly lit Micro symbols.

For a positive control, generate public digits `123456789` with Segno
`make_micro`, version M3, error M, no boost and a four-module quiet zone.
Use the address fixture offset and require format 2, the exact digest
and at least two calls. Black on white gave 35/35 at each of scales
18 and 12. White on black at scale 18 also gave 35/35. Rectangular
Micro was tested with controlled reader outputs only.

The motion challenge alternated horizontal offsets −200 and −56 each
1.1 s with gray 24 UR at 10 symbols/s. Four 240-frame runs returned
101, 98, 99 and 100 matching results. There were no bad results and no
Micro candidates rejected. This run does not measure a false-positive
rate or prove the optical error eliminated. An additional 144-frame
motion run gave 63 matches at 25.77 steady attempts/s. Alternating
polarity at 255 gave 136/144. A scale-7 address gave 60/60.

With this guard the app checks completed in 507 ms (bright address),
2388 ms (SeedQR at 16), 11855 ms (15-symbol/s UR at 24) and 1559 ms
(15-symbol/s UR at 255). The dim UR result is slow despite the measured
21.99 attempts/s. Track reconstruction time as well as scan cadence.

## Overlapping white balance setup

Temporary RAM image `12c3ede3` timed 12 bright preview openings. The
median elapsed times below come from the board counter. Probe overhead
is included. The initial profile parse finished 3982 µs after entry
while the camera was still waking.

| Stage | Median time from preview start, µs |
| --- | ---: |
| Sensor awake | 21027 |
| Receiver prepared | 26948 |
| Sensor configuration verified | 50337 |
| Third RAW frame complete | 152450 |
| First ISP output verified | 163228 |
| Start white-balance initialization | 165233 |
| White-balance session created | 174318 |
| First feedback result | 177437 |
| Ready | 177623 |

Constructing the white-balance session took about 9.1 ms. It uses the
fixed 2304×1296 dimensions and the white-balance calibration only.
Preview now prepares it alongside the JSON while the sensor wakes.
The temporary boxed calibration moves into the feedback session and
is dropped on an error. Live HTS, measured frame period, AE overrides,
statistics consumption and the three-frame startup stay in order.

Image `30181fbb3508a985d67d5ec4416122f34dbcba2cde478f9da3ee5a6ce2f5dce8`
gave 163080.5 µs first ISP, 168404.5 µs ready (168154–168633), 179 ms
to a verified address and 263.5 ms to fetch the second frame, all
medians over 20 openings. Ready time fell 25.2% from the first Rust
reader's 225047 µs. The 20 payload and heap checks, two interleaved
stills, meter, all Bayer presets, manual control, flicker, color,
persistent preview and generic QR gates passed.

## Shutter and rolling-sum comparisons

On `30181fbb` we tested the 15-symbol/s public UR at 24. Manual trials
kept integration lines × requested gain code approximately constant,
starting from 1224 × 3740. Each test used 68 captures. We reversed
the order for a second sweep. The 1360-line mode runs near 33.33 ms.

| Lines | Nominal ms | Q7 gain code | Forward matches | Reverse matches |
| ---: | ---: | ---: | ---: | ---: |
| Automatic | Variable | Variable | 42 | 33 |
| 1224 | 30 | 3740 | 34 | 32 |
| 816 | 20 | 5610 | 33 | 34 |
| 680 | 16.67 | 6732 | 29 | 33 |
| 1020 | 25 | 4488 | 32 | 33 |
| 408 | 10 | 11220 | 30 | 34 |
| 340 | 8.33 | 13464 | 28 | 14 |

At 20 and 10 symbols/s, starting from 1224 × 4500, the single sweep
at 1224, 816, 680 and 408 lines produced 22, 13, 2 and 7 matches of
68. A shorter shutter can reduce mixing while the display changes, but
increasing gain also amplifies noise and can change the reader path.
There was no repeatable case for overriding calibrated AE.

The Rust smoother now retains two vertical sums when it moves one
pixel. The threshold pass updates entering and leaving rows together
and handles the constant-width interior separately from clipped edges.
No coefficients or thresholds changed. The independent ARM tests
passed for the complete and cropped planes.

Image `aef03834770af8175c61725f6fe2cd896ab1bb511b4463ad7ab7220e9cf075a6`
reduced median preparation and clearing time for two-call confirmed
UR reads from 9272 to 6105 µs at 20, and from 9247.5 to 6123.5 µs at
22 compared with `1dc1a92f`. The blank control's single-call local
misses went from 10312 to 6377 µs, 32 samples in each group. Native
reader time is excluded. These are different live captures with varying
tracking regions, so the timings are approximate.

The public UR at 20 gave 49/106 at 24.84 steady attempts/s. At 22 it
gave 67/106 at 29.87 attempts/s. The bright 15-symbol/s fixture gave
110/110 at 30.00 attempts/s. Blank gave 0/82. Dim address results varied
substantially, including 6/106 at 20, despite the unchanged pixel math.
The app completed the address at 20 in 1638 ms and SeedQR at 16 in
1051 ms. Animated UR completed in 4899 ms at 20 (5 symbols/s),
2138 ms at 22 (10), 9976 ms at 24 (15) and 1559 ms at 255 (15).

## Faster conversion of the live ISP output

The ISP writes uncached NV12. The native LVGL path used to convert each
row into SPI byte order and then swap all pixels into a second buffer.
It now stages just the needed Y and UV rows with the ARM burst reader
and writes little-endian RGB565 into LVGL's owned surface. The 1280 bytes
of temporary storage are cleared. The direct-to-panel path retains SPI
byte order. The browser uses the same conversion with slice copies.
`mise run baremetal:app:rgb:check` compares every output pixel with the
previous row converter for both geometries, including unaligned input
and destination guards.

Use [camera_paint_gate.py](../../micropython/camera_paint_gate.py) on the
public bright address. Hold the first completed frame with 122 exposure
lines. Exclude one warmup update and start each of 64 samples with DMA
idle. Submit time covers pixel conversion, UI work and transfer submission.
Finish time includes the transfer and a 1 ms completion poll. Both builds
ran at 14.229 MHz SPI on the full 320×240 panel.

| RAM build | Mean submit ms | Range ms | Mean finish ms | Range ms |
| --- | ---: | ---: | ---: | ---: |
| `aef03834` | 25.328 | 25–26 | 112.609 | 112–113 |
| `79e8079e` | 7.375 | 7–8 | 94.562 | 94–95 |

The foreground cost fell 70.9%. The full update fell 16.0%.
For sustained operation run [scan_dma_soak.py](../../micropython/scan_dma_soak.py)
with `SPI_LIMIT=15000000` and the public UR PSBT at 255, scale 11, offset
−128. These trials include camera, live reader and LCD progress. Hits
include repeats and no transaction is assembled.

| Requested symbols/s | Attempts | Hits | Time ms | Attempts/s | Full paints | Paints/s |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 6 | 900 | 720 | 30047 | 29.95 | 271 | 9.02 |
| 20 | 900 | 524 | 30037 | 29.96 | 300 | 9.99 |

Every submitted transfer completed. The overlay tests covered both edges,
colors and 20 teardowns. All 61 clock-sweep transfers completed. The three
genuine M3 cases above passed again on 105/105 captures. Median ready
time over 20 openings was 168310 µs with a verified address at 179 ms.

On RAM image
`79e8079e6b321c116b56633fb2a2d5a3277df9dc18fe9a131edf4662bde0564b`
the app routed the bright address in 495 ms and SeedQR at 16 in 1051 ms.
All five UR scans reconstructed the expected public transaction and
reached seed selection. These single runs include routing and startup.
The attempt rate covers the interval between first and last attempts.

| Gray | Requested symbols/s | App attempts/s | Total ms |
| ---: | ---: | ---: | ---: |
| 20 | 5 | 18.60 | 9648 |
| 22 | 10 | 20.15 | 2741 |
| 24 | 15 | 19.60 | 2604 |
| 255 | 15 | 28.33 | 1605 |
| 255 | 20 | 26.51 | 1382 |

## Full-range exposure grid

The calibrated exposure translator corrects 225 cells per preview.
For full-range luma with signed channel magnitudes up to 1024, Rust now
evaluates the decimal weights as integers in thousandths. The bound in
[ae.rs](../../../firmware/rkaiq-rs/src/ae.rs) limits the difference from
the original fused calculation to less than one thousandth. Exact
half-integers still use the fused calculation in its original order.
Large channels and limited range retain the original path too. This
leaves the exposure decision, histogram and sensor policy unchanged.

`mise run camera:rust:test` now compares every 8-bit RGB combination
(16777216) and a signed boundary set to the previous calculation. The
9050 ARM numerical cases also passed. `mise run camera:rust:ae-grid` and
`mise run camera:rust:ae-big-grid` reported zero differences over 1000
cases each against the original instructions with the modeled roundf
call. They include complete output records and weighted means.

Use [camera_light.py](../../tools/camera_light.py) with `--count 110
--meter`. Discard the first ten frames and take the median feedback time.
The two images used identical starting camera and display settings. The
sensor exposure and symbol phase can vary across live sessions.

| Fixture | Gray | Previous µs | Integer grid µs |
| --- | ---: | ---: | ---: |
| Address | 255 | 1546 | 1142 |
| UR at 20 symbols/s | 255 | 1558 | 1391.5 |
| UR at 15 symbols/s | 24 | 1316.5 | 966.5 |
| UR at 5 symbols/s | 20 | 1092 | 955.5 |

Image `5e0dbbe37233edcb7643c9ff9277349e94022616fd6a479c0c842c7e67039e26`
passed all 20 openings, two still captures, manual controls, meter,
flicker, color, Bayer profiles, preview and QR. The bright address
gave 110/110 at 30.00 attempts/s on both images. At gray 24 and 15
symbols/s the matches fell from 91/110 to 41/110, and at 20 and 5
symbols/s from 47/110 to 25/110. These timings do not establish a
sensitivity improvement. The app passed all seven cases, including
UR at 24 at 10, 15 and 20 symbols/s in 2096, 2605 and 3080 ms.

## Shared ISP copies and feedback

Once ISP DMA has completed, the statistics, Y and UV buffers live in
normal uncached memory. [One copy routine](../../src/isp_copy.rs) now
serves metering, QR and LVGL. It uses 32-byte ARM bursts when both
addresses have 8-byte alignment and copies any tail in Rust. The 13040
statistics bytes require 407 bursts and a 16-byte tail. The metadata
barrier, checks on measurement and frame IDs, gain readback and overrun
checks stay in place. The aligned statistics snapshot is cleared in
8-byte volatile stores even on an error. The meter stops timing before
the snapshot destructor, so this change to clearing is outside the table.

RAM image `2cb1a26635c07baa3db477d4439fed17fd4df5f7c0668241de60ed045ec08596`
repeated the preceding 110-frame trials. These are independent captures
of public targets. The table uses the same 100 post-warmup feedback
samples per row. Match counts include all 110 attempts.

| Fixture | Gray | Feedback µs | ISP µs | Matches | Steady attempts/s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Address | 255 | 1029 | 8951 | 110 | 30.00 |
| UR at 20 symbols/s | 255 | 1030 | 8951 | 74 | 30.00 |
| UR at 15 symbols/s | 24 | 554.5 | 8951 | 38 | 25.85 |
| UR at 5 symbols/s | 20 | 556 | 8951.5 | 28 | 23.53 |

The 20 openings gave median 163189.5 µs first ISP output, 167992.5 µs
ready (167713–168070), 179 ms to a verified bright address and 263 ms
to fetch the second frame. All 20 heap checks and both stills passed.
The three startup frames and the 80 ms settling guard are unchanged.

`mise run baremetal:qr:luma` now covers 40 completed ISP copies,
including zero length, short tails and the full statistics record,
plus 537600 RGB565 pixels on emulated ARM. It checks the entire
little-endian result and destination guards for aligned and unaligned
inputs and outputs in both display sizes. The existing reduction, crop,
smoothing and threshold comparisons passed. Rebuilding after enabling
the exhaustive test by default produced identical raw firmware
(`1d813b103d17a76a2f3d0dcd52593ab2c332d8f06a5c3ed4da04a953a9a1b3f3`).
The packaged images differed in two header bytes and their four final
bytes. The RAM hash above identifies the package actually loaded.

On this image the live-frame display check gave mean 7.359 ms submit
and 94.797 ms finish with divider 14. Manual, meter, flicker, color,
Bayer, preview, QR, overlay and clock-sweep checks all passed. The
[unrelated-frame test](camera-performance.md#recovering-from-an-unrelated-frame)
again injected exactly one text result during live UR PSBT assembly.
The application verified the public transaction and reached seed
selection in 2669 ms.

## Animated QR density and speed

Firmware source `2979ef0`, the RAM package above and the public
one-input, two-output UR PSBT. The [24 standard trials](../../evidence/camera-reader-sweep.csv)
used a 30-byte fragment limit, 12 source and 12 extra fountain frames.
The 41-module grid includes the quiet zone. The panel used 11 pixels
per module, horizontal offset −128, dark value zero and the white
levels below. The host scheduled playback from its monotonic clock
and checked framebuffer writes by readback. The panel and camera
were unsynchronized.

Four passes alternated forward and reverse order. The app ran its
normal ScanView through transaction assembly. All 24 reached seed
selection with a matching digest prefix, input and output counts and
completed LCD DMA. The USB timeout was 12 seconds. Median attempts/s
uses the rate for each run, calculated from N−1 intervals between N
decoder calls. Total app time also includes startup, teardown and routing.

| Gray | Requested symbols/s | Verified | Median attempts/s | Median app ms | Range ms |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 255 | 10 | 4/4 | 28.68 | 1871 | 1871–1872 |
| 255 | 15 | 4/4 | 28.33 | 1574 | 1558–1582 |
| 255 | 20 | 4/4 | 24.53 | 1354 | 1327–1428 |
| 24 | 10 | 4/4 | 25.48 | 2116.5 | 2051–2609 |
| 24 | 15 | 4/4 | 18.60 | 2638.5 | 2603–2806 |
| 24 | 20 | 4/4 | 20.06 | 2998.5 | 2634–3679 |

For this fixture use 20 symbols/s in bright conditions and 10 when
lighting is variable. At gray 24, 10 completed sooner than 15 or 20.
The faster setting cannot guarantee that all source fragments are
sampled. Sensor integration spans much of a symbol interval in dim light.
The individual slower runs elsewhere in these notes still matter.

### Verification scope

The host suite covered 183 bare-metal tests, 10 reader tests, five
RGB tests, three exposure hold tests, two Bayer tests and nine build
configurations. Alongside the exposure checks, the Rust reconstruction
matched the original ARM reference in `camera:rust:statistics` (100),
`camera:rust:ae-histogram` (1000), `camera:rust:ae-measurement` (2000),
`camera:rust:awb-translation` (1000) and `camera:rust:awb-measurement`
(2000). These comparisons cover the selected functions and inputs.
Browser tests included the packaged simulator, separate desktop and
mobile sizes, public UR reassembly and camera-based seed generation.
No firmware was written to persistent storage.

### Denser animated symbols

The [density trials](../../evidence/camera-density-sweep.csv) kept the
same public transaction and offset. Generate each deck with
`baremetal/tools/bench_fixtures.py ur-psbt` and `--fragment` set to
80, 120 or 200. This is the maximum fragment size in bytes. The UR
encoder chooses the actual length. Include all 12 extra fountain symbols.
For the first pass run each deck at 10, 15 and 20 symbols/s at both
levels, one scan per cell. Every scan started in the app with no reset
record. Incomplete means no USB completion marker within 12 seconds.
There are no inferred attempt counts or timing values for those trials.

| Fragment limit | Grid including border | Pixels/module | Deck frames | Verified at 255 | Verified at 24 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 80 | 49 | 10 | 17 | 3/3 | 0/3 |
| 120 | 57 | 9 | 15 | 0/3 | 0/3 |
| 200 | 65 | 8 | 14 | 0/3 | 0/3 |

At 255 the 80-byte limit completed in 997, 1879 and 1330 ms at the three
rates respectively. One quick result is insufficient to recommend it
over the 30-byte setting. The USB gate records the final application
result. A timeout alone cannot distinguish zero optical matches from
repeated fragments or a stall during assembly.

On the second pass at gray 24 and 10 symbols/s, filling more of the screen
with 12, 10 and 9 pixels/module respectively gave three more timeouts.
On passes three through five we reduced the drawn size. All nine scans
completed at 10 symbols/s. The code width below excludes the four-module
quiet zone at each side. The light level and speed in each row also
occurred in the first pass, where all three timed out.

| Fragment limit | Gray | Pixels/module | Code width on panel | Median app ms | Range ms |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 80 | 24 | 8 | 328 | 1406 | 1395–1407 |
| 120 | 255 | 7 | 343 | 884 | 883–896 |
| 200 | 255 | 6 | 342 | 611 | 610–611 |

Pass six kept these smaller sizes and tested the 120 and 200 limits
at gray 24. Both completed at 10 symbols/s in 1118 and 1038 ms
respectively. Across all 32 density trials, the initial sizes gave
3/18, the larger sizes gave 0/3 and the smaller sizes gave 11/11.
The smaller tests used only 10 symbols/s. Test the other rates
before extending the recommendation to faster playback.

The standard 30-byte fixture has a code width of 363 pixels. Start near
330–360 pixels of active code on this particular monitor and mount, leave
the quiet zone visible and adjust from there. A larger target can be
harder to frame. The observed changes cannot isolate cropping, position,
sampling phase, optical blur or exposure. The 200-byte result involved
only two calls separated by 93 ms, so a rate from that run is a poor
estimate of sustained performance.

As an independent control, ZBar decoded all 162 distinct rendered
test frames across these ten deck/size combinations in a host check
at full contrast. Each deck reassembled to the original public CBOR
bytes. On the Pico, bypass the camera and place each systematic source
part of the dense fixtures at six pixels/module, centered in a white
640×480 luma plane with the same border. All ten source symbols matched
their SHA-256 checks through `qr.decode`. Passing those bytes to
`DecodeQR.add_data` reassembled all three public transactions, checking
input and output counts and the expected digest prefix. This isolates
the generic decoder and parser from the live camera and tracking path.

### Sustained check on the final RAM build

At 20 requested symbols/s on the bright 30-byte fixture, 900 attempts
took 30.144 seconds. There were 521 hits including repeats, 301 full
LCD updates, 29.86 attempts/s and 9.99 paints/s. All 301 transfers
completed with no busy, error or pending restore flag. The soak test
omits transaction reconstruction. Use the separate ScanView results
above for real application throughput.

All 105 live Micro M3 observations returned the correct symbol and
format. The normal scale-18 test recorded one unconfirmed candidate
during a scan that subsequently succeeded. Neither the scale-12 nor
the inverted scale-18 run recorded a rejection. A rejection alone
does not establish that the candidate contained incorrect bytes.

The final application checks reached address verification at 255 in
493 ms and at 20 in 4105 ms. SeedQR reached finalization in 900 ms
at 24 and 1324 ms at 16. UR at 20 and 5 symbols/s took 4816 ms at
20.30 attempts/s. UR at 22 and 10 symbols/s took 2106 ms at 22.73
attempts/s. These are individual scans on the same reworked board.

After all density trials the meter gate passed again. The interactive
ShieldSigner application restarted from RAM and stayed in the foreground
for the seven-second check. The host touch menu resumed on tty8.

### Bounded ScanView checks

[The optical trial helper](../../tools/optical_trial.py) enables an optional
mode of the existing [ScanView gate](../../micropython/optical_scan_gate.py).
Give `script` the case, the SHA-256 hashes of the public deck in playback
order, and a 500–60000 ms application budget. The test observes extraction
before the consecutive-part filter. It checks every nonempty result against
the deck, counts repeats and records which symbols appeared. The application
still parses and reconstructs the transaction. The host checks the final
route, full digest, input and output counts, completion marker and LCD
transfer count. SeedQR and address checks compare a full digest too.
Use only public fixtures.

On expiry the test unwinds after the next attempted frame, closes the
camera and drains the display. This is a cooperative budget. Startup,
a long read, teardown and successful routing can take the total past
the budget. Keep a separate USB timeout to catch a hung board. A clean
expiry can distinguish zero reads from partial reconstruction. A reset,
unknown symbol, wrong digest or missing completion marker invalidates
the run. A single attempt has no first-to-last rate.

On the reworked Full Pico, a deliberate 800 ms limit on the 30-byte UR
deck reached 28% with 15 reads, then exited cleanly. A 5500 ms limit
allowed the same target to complete in 1806 ms. A black screen expired
with zero reads in seven attempts. The next address opened verification
in 493 ms without a reset. The original unbounded gate remains available
for paired timing comparisons without per-symbol hashing.

### Reading through a reflection

The [room-light comparison](camera-glare.md) covers matched shutter and
gain tests, the blue contrast fallback, identical-frame comparisons and
bounded application trials. The [alignment procedure](optical-sweep.md#measure-alignment-and-reflections)
measures the weakest part of a target under fixed exposure.

## Faster search while aiming

One shaded Full Pico, January 1, 2027. The fresh calibration matched
21 of the 25 displayed locations with 2.51 px RMS error. At fixed
exposure black-panel Y peaked at 67 and the gray 24 minus black
difference was 26 at the weakest sample and 41.8 on average. The
[room-light experiment](camera-glare.md) describes the earlier glare.

### Two scales need different methods

[A diagnostic built on the first color reader](../../evidence/camera-shaded-frames.csv)
ran several methods on each of 91 preview frames. At gray 24, automatic
gain rose to about 28× after shading. Both smoothed Cb reads matched
each other and the expected public symbol on all eight 30-byte frames.
Neither ordinary full resolution nor 2×2 averaging matched any of those
eight. The 200-byte target reversed that result. Full resolution matched
10 of 12 while the reduced and Cb methods matched none. Preserve both
paths. The reader now tries one Cb pair during the four cheaper search
attempts at 24× to below 48×, while keeping the first high-gain luma
attempts. Confirmed color tracking may continue across 24×.

### Limiting repeated full-frame searches

[Reader schedule](../../qr/README.md#searching-after-a-miss) and
[39 fixed-scene probes](../../evidence/camera-search-probes.csv).
Build IDs below are prefixes of SHA-256 hashes of RAM downloads.

| Build | Change | Oversized target attempts/s | Full searches per 100 attempts | Gray 32 blank attempts/s | Gray 24 matches per 54 attempts |
| --- | --- | ---: | ---: | ---: | ---: |
| `e356320e` | Normal path of the diagnostic with the original mid-gain fallback | 10.01 | 100 | 14.99 | 8 |
| `74597983` | Four cheaper retries in each gain range | 21.86 | 20 | 25.27 | 30 |
| `912f398b` | Also detect new detail in bright scenes | 21.86 | 20 | 25.00 | 22 |

The oversized 30-byte symbol uses 14 panel pixels per module, beyond
the camera's usable framing in this position. It yielded zero matches
in each run. The blank stayed blank. Rates use the second half of each
probe, excluding startup. For gray 24 use 11 pixels per module and
10 symbols/s. Every match was checked against the public deck. Changes
in AE, tracking region and animation phase affect hit counts. The bench
does not establish that one of the two retry builds wins in dim light.

### Keeping the first read fast

The slower schedule alone could delay a new native-only symbol.
[Three 240-frame probes per build](../../evidence/camera-search-arrivals.csv)
alternated a white panel and an animation every 1.2 s. At three pixels
per module a first hit from startup went from 317 to 1086 ms. For the
next three measurable appearances, the estimated reader delays went
from 21, 21, 21 ms to 121, 55, 55 ms. With the edge-count trigger, the
first hit came at 319 ms and the three reappearances took 23, 22, 21 ms.
An independently staged [arrival profile](optical-sweep.md#first-read-after-a-blank-panel)
then caught all 18 measured reappearances. This experiment covers
a white background. A new target against existing text or clutter may
still have to wait for the next scheduled full attempt.

### Application checks

[Eight ScanView challenges per build](../../evidence/camera-search-app.csv)
include the oversized target, small codes and dim animations. On the
final build the oversized target gave 54 attempts over a 3200 ms budget,
up from 29. The rate during scanning went from 10.03 to 18.11 attempts/s
with the LCD and application running. Both small targets verified.
At gray 24, 10 and 15 symbols/s completed but 20 timed out.

[The subsequent smoke and density tests](../../evidence/camera-optical-shaded.csv)
used the [public profiles](optical-sweep.md) on the same RAM build
from `72e3d6f`. All eight smoke conditions passed. In the density
profile 12/12 bright and 9/12 dim transactions verified. At gray 24,
30-byte fragments at 15 and 20 symbols/s and 200-byte fragments at
20 symbols/s remained partial. All four fragment sizes at 10 symbols/s
verified at both levels. There were no skipped source slots. Use
10 symbols/s for this shaded bench when illumination is uncertain.
See the [reader-only and application timing definitions](optical-sweep.md#interpret-the-csv)
before comparing attempt rates with panel updates or verified payloads.

### Sustained preview and reproducibility

The [DMA stress gate](../../micropython/scan_dma_soak.py) ran twice with
900 frames, a requested SPI limit of 15 MHz and a measured configuration
of 14,228,571 Hz. It counts nonempty QR results including repeats. It
does not reconstruct the transaction or verify its digest. The optical
application tests above perform those checks. The camera used the
calibrated exposure curve for both runs.

| Panel gray | Symbols/s | Elapsed ms | Nonempty reads | Attempts/s | LCD transfers | LCD updates/s |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 255 | 20 | 30036 | 596 | 29.96 | 300 | 9.99 |
| 24 | 10 | 33857 | 609 | 26.58 | 323 | 9.54 |

Both runs drained all submitted transfers with no DMA errors or pending
restore. On 20 preview openings the median first ISP output was 162952 µs,
ready time 167815.5 µs and first verified address 179 ms. The second
frame was available at 263 ms. Both interleaved stills passed and native
heap use returned to the warmed baseline after each check.

Firmware inputs from `72e3d6f` produced the tested RAM download
`912f398b01666ae0964883c80e131690d01599d13fec518326912783cfc8ce56`.
A new build at `361ed98` after the bench changes had the same raw
firmware SHA-256,
`6af0b05b1e038dae7d3ec34d35a278ac4abc50d332f1469f0a9283977d8efe7e`.
Only the packaging timestamp and final four bytes differed in the RAM
download. Compare raw firmware for reproducibility. The temporary
diagnostic entry point was absent. See the [AE trial results](optical-sweep.md#follow-up-at-gray-24)
for the fast, dim use case.

The real-board gates for native ZXing fixtures, persistent preview,
metering, manual exposure, 50/60 Hz timing, Bayer noise reduction and
color controls also passed. Rechecking the session after the paired
trials found the normal AE setting, no active preview, no retained
reader statistics and no reset record.

## Chroma at high gain

The normal SC3336 mode uses 1360 total lines. At a measured period near
33.33 ms, 1224 integration lines expose for about 30 ms. The local kernel
reference (`drivers/media/i2c/sc3336.c`) and the bare-metal driver use
Q7 gain codes and the same coarse stage progression through 48.64×.
The reader's 24× and 48× thresholds are empirical. They are not exact
sensor register boundaries. No shutter override, new ISP table or
ZXing edit is needed for the following change.

### Comparing the same completed ISP frame

Two RAM diagnostics compared preprocessing paths against identical
NV12 samples. After 14 preview frames the probe ran every method on
each new image before requesting the next one. Every nonempty result
had to match the SHA-256 of a generated public symbol. Two threshold
results counted as a pair only when both matched the same symbol.
These slow multi-method probes measure recoverability. Their frame
counts should not be used to estimate live scan speed.

[All 434 frames](../../evidence/camera-gain-pairs.csv) are grouped
by series and method. In each series the character positions refer to
the same sensor frame across rows. A period marks a failed pair. A–X
index the public deck. The 164 exploratory frames used 16 methods.
The 270 repeat frames used four, reversing the order of calls in the
second pass. The first series used RAM download `544f39b2955c033d`.
The repeat used `06656022a8fbb1e8`. These temporary probe functions
are excluded from normal builds.

To reproduce the transforms, start with a 2×2 average of Y. Add
`cb × (Cb − 140) + cr × (Cr − 121)` using the matching UV sample and
clamp to 0–255. Smooth when indicated. Compare against the clipped
square with the listed radius and bias, then repeat with radius and
bias both increased by one. Methods 0, 2 and 4 differ only in Cb
weight. The two manual controls used 1224 lines with gains 3840 and
1800. The remaining exposures were automatic.

| Gray 24 animation, repeat | Frames | Luma pair | Cb weight 4 | Cb weight 2 |
| --- | ---: | ---: | ---: | ---: |
| 10 symbols/s | 90 | 0 | 65 | 66 |
| 15 symbols/s | 90 | 0 | 26 | 41 |
| 20 symbols/s | 90 | 0 | 33 | 37 |

Across all 410 frames in the 24× to below 48× band, the lighter weight
gave 232 confirmed matches and the stronger one gave 189. They shared
185. Weight 2 alone recovered 47, and weight 4 alone recovered four.
This includes static targets and the exploratory samples. Frames within
a run are correlated. At lower gain the earlier glare tests remain the
basis for weight 4. Keep luma available for other spectra and for dense
symbols, especially when the native resolution is needed.

### Changing the live fallback order

The [interleaved ScanView trials](../../evidence/camera-gain-scan.csv)
used the second RAM diagnostic with a fixed 30 Hz mode unless the
`late_lines` column is nonzero. All runs used the calibrated AE curve.
The public PSBT had to route correctly with the exact expected digest.
Every source slot was served. Reader and camera trial details are in
the CSV. The 96 application trials can also be replayed offline.

| Reader | First seven scenes | Gray 24, 20 symbols/s, eight starts | Density and light checks |
| --- | ---: | ---: | ---: |
| Previous | 5/7 | 2/8 | 10/12 |
| Strong | 4/7 | — | — |
| Reduced | 6/7 | 6/8 | 12/12 |
| Frequent | 6/7 | 3/8 | 12/12 |

The previous search used the Cb pair on the second quick retry at
24× to below 48× gain. Strong also tried it first after an exhaustive
reduced miss at that gain. Reduced kept that earlier attempt and halved
the Cb weight. Frequent additionally switched to Cb, wide, Cb, ordinary
for the four quick retries. Retain the **reduced** policy. It keeps
the wide and fine luma alternatives in the retry cycle. The regular
2×2 pass, native search, same-frame agreement requirement and rejection
of unconfirmed Micro QR candidates are unchanged.

The separate eight-start variant marked `late_lines = 48` requested
extra blanking at the first attempt starting at least two seconds into
the scan. `change_after` is the number of that attempt, or zero when
the scan finished too early. This diagnostic finished 8/8 with a
2759 ms median. The six successful reduced scans without the extra
lines had a 2051 ms median. Success-only medians exclude timeouts.
The original timing experiment and control comparisons are in
[the blanking notes](optical-sweep.md#sc3336-vertical-blanking-comparison).

## Combined reader, timing and assembly build

The application and simulator inputs are at `888116b`. The Full Pico
download used for the [integrated scans](optical-sweep.md#integrated-full-pico-check-at-888116b)
was `1466e91f6b3234b2685adb4989a9d78223a8a00dc751ca3857a9b39b9529e4db`.
All 349 recorded build files matched their manifests, including 344
tracked inputs checked directly against that commit. A separate rebuild
gave an identical raw firmware image with SHA-256
`23c7bae49740eabd3cb5e19778531d240a138a43d0b2eb9cf0dff12a72b2db0b`.
Only bytes 19–20 and the last four bytes differed in the 3,078,592-byte
RAM package (zero-based offsets).

On this image, 20 camera openings gave a median first ISP output at
163196 µs, preview ready at 168089.5 µs and first exact bright address
at 179 ms. The second frame arrived at 263 ms. Both interleaved stills
passed, and native heap use returned to baseline after every opening
and still. The on-board controls covered manual exposure, mains timing,
Bayer, color, persistent preview, live metering and the [delayed frame
interval](camera-performance.md#delayed-scan-timing). Native ZXing
fixtures, UR, animated display, decode and scan-loop checks also passed.
The calibrated target and default 50 Hz setting were retained.

### Simultaneous decoding and LCD transfers

The [DMA soak](../../micropython/scan_dma_soak.py) requested 15 MHz
and measured a configured SPI clock of 14,228,571 Hz. It sends a
synthetic progress counter to the preview. These are reader attempts
and nonempty results, including repeated QR codes. This test leaves
multipart assembly and its timing callback idle.

| Gray | Source symbols/s | Frames | Elapsed ms | Nonempty results | Attempts/s | LCD transfers | Paints/s |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 255 | 20 | 900 | 30045 | 492 | 29.96 | 301 | 10.02 |
| 24 | 10 | 900 | 33625 | 656 | 26.77 | 333 | 9.90 |

All 634 transfers completed. DMA reported no error, outstanding work
or pending restore at either teardown. For exact symbol validation
and full application latency use the integrated optical trials above.
