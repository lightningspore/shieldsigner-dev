# When an SC3336 exposure actually appears

On the reworked Full Pico, the **third completed RAW frame** after
the reference frame tracked the new setting across 915 steps. The
second frame could still be showing the old scene brightness or a
large transient. A register readback alone misses this effect.

This result concerns one sensor in the 2304×1296 linear mode and the
[bare-metal driver](../../src/camera/sc3336.rs). Use the
[Linux SOF experiments](../../../reverse-engineering/rkaiq/AE.md#physical-combined-gain-response-development-0032)
for the earlier driver measurements. Here the reference event is
**end of frame** and the write starts partway through the following
cycle. A count from start of frame has a different origin.

## Separating shutter and gain

The [numeric capture](../../evidence/camera-sc3336-latch.csv) contains
a grid of 532 changes followed by 383 checks around the transients.
Each step has a reference reading (0), five subsequent readings (1–5),
control timing and the requested Q7 gain codes. There are no pixels
or decoded messages in the file.

For the main grid, the source was a stationary flat panel at gray
255 or 24. The following pairs were applied in both directions. Each
entry is integration lines × Q7 gain code. Divide a gain code by 128
for the requested multiplier. The physical gain is quantized.

| Panel | First setting | Second setting |
| ---: | ---: | ---: |
| 255 | 61 × 128 | 244 × 128 |
| 255 | 61 × 128 | 61 × 512 |
| 255 | 61 × 128 | 122 × 256 |
| 24 | 408 × 3584 | 1224 × 3584 |
| 24 | 408 × 3584 | 408 × 10752 |
| 24 | 408 × 1536 | 1224 × 3584 |
| 24 | 408 × 10752 | 1224 × 2048 |

Repeat each pair at 19 requested write phases between 1.4 and
32 ms after the reference end, with both 1,360 and 1,408 total lines.
The respective measured periods were about 33.333 and 34.510 ms.
Use the actual start and verification timestamps when comparing waits.
The six writes and six readbacks took 1,478–1,481 µs. A write near
the next end can delay observing it. For the 32 ms phase, some first
end observations were about 0.15 ms late.

Relative to the full change from reading 0 to 5, all third readings
were within 2.3% of reading 5 on this grid. For all 915 steps, including
those whose endpoints were nearly equal, the largest absolute difference
between readings 3 and 5 was 3.56 RAW counts on a 0–1023 scale.

## An unexpected high-gain transient

Increasing exposure from 408 to 1,224 lines with **gain held constant**
produced the following medians over three phases. The two adjacent
gain codes switch the sensor's `0x3e09` analog stage from `0x4f` to
`0x5f`. The fine gain changes from 255 to 128. The two settings give
nearly identical steady brightness.

| Panel | Gain | Before | End 1 | End 2 | End 3 | End 5 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 24 | 6225 | 192.4 | 192.2 | 193.0 | 442.6 | 442.4 |
| 24 | 6226 | 191.1 | 191.1 | 258.9 | 441.7 | 441.8 |
| 24 | 10752 | 280.7 | 281.0 | 397.6 | 713.0 | 711.6 |
| 0 | 6225 | 92.3 | 92.6 | 92.6 | 145.1 | 145.0 |
| 0 | 6226 | 91.7 | 91.9 | 159.5 | 144.4 | 144.3 |
| 0 | 10752 | 111.2 | 111.0 | 227.8 | 201.0 | 201.0 |

The `length` and `dark` groups used phases 11, 22 and 30.5 ms.
Gray zero is the lit monitor's black field in the room. At code
10752 the second reading rose about 117 counts above the old level
under both lighting conditions. On black it even exceeded the new
steady value. This is consistent with an additive offset. The
internal sensor mechanism is unresolved.

The `threshold` group lowered the ending gain to 2048. The second
reading still jumped from 193.7 to 259.2 across the same starting-code
boundary. The `crossing` group shows the effect without changing the
gain stage during a step. In the grid's most extreme case the shutter
lengthened and gain fell from 10752 to 2048 at a 2 ms phase in the
1,408-line mode. The means went from 282.9 to 399.4, 714.5 and 191.1.
Feeding the transient to AE could lead to a correction in the wrong
direction.

## How to repeat the measurement

A temporary RAM diagnostic based on `4fec566` (download prefix
`d89ceca48d6c2498`) reused the SC3336 mode, control writes and
register verification. The normal app has no live register interface.
For a new instrumented run, use the public flat chart from the
[focus experiment](../app/camera-performance.md#measuring-the-noise-floor)
and keep the development board under exclusive control.

1. Open manual preview, take four frames and leave the receiver running.
   For the longer frame interval, use the same VTS write as ScanView.
   Apply the start setting and let five ends pass before collecting steps.
2. Clear stale status, poll a fresh single frame end, timestamp it at
   24 MHz, acknowledge it and take reading 0 from the completed slot.
   Keep alternating slots. Reject FIFO errors, multiple ends, repeated
   slots, an end during sampling, a missed period or a timeout.
3. In each completed RAW10 slot take five bands, each 32 rows high,
   starting at rows 344, 488, 632, 776 and 920. The stride is 3,072
   bytes. At byte offsets `1200 + 20 * i` for `i = 0..23` in each row,
   read a little-endian 32-bit word and add its two low 10-bit samples.
   This balances the Bayer phases. Only sums leave the board.
4. After reading 0, wait to the requested phase and call `apply_linear`
   once. Record actual start and completion of all readbacks. Poll the
   next five ends in order and repeat the same sampling. The longest
   sample pass was 1,489 µs. Times in the CSV are µs from end 0.
5. Stop preview and discard buffers before leaving the diagnostic.
   Never treat this bench path as entropy input or as a scanner setting.

## Recheck the wait against the recorded ends

The following calculation takes the first end strictly after a proposed
delay from the last readback. It assumes prompt polling. The live scanner
also has to handle delayed consumers, buffer ownership and ISP work.

```sh
mise exec -- uv run --python 3.13 python - <<'PY'
import csv
with open("baremetal/evidence/camera-sc3336-latch.csv") as f:
    rows = list(csv.DictReader(f))
for wait in (66_000, 68_000, 72_000, 80_000):
    counts = [0] * 6
    peak = 0
    for row in rows:
        cutoff = int(row["verified_us"]) + wait
        i = next(i for i in range(1, 6) if int(row[f"end{i}_us"]) > cutoff)
        counts[i] += 1
        peak = max(peak, abs(int(row[f"raw{i}_sum"]) - int(row["raw5_sum"])))
    print(wait, counts[2:5], round(peak / 7680, 2))
PY
```

| Wait | End 2 | End 3 | End 4 | Largest difference from end 5 |
| ---: | ---: | ---: | ---: | ---: |
| 66 ms | 14 | 901 | 0 | 370.10 |
| 68 ms | 0 | 845 | 70 | 3.56 |
| 72 ms | 0 | 629 | 286 | 3.56 |
| 80 ms | 0 | 413 | 502 | 3.56 |

The grid deliberately samples late writes more heavily than an ordinary
scan. These counts cannot predict a frame-rate improvement. The early
phases also show why a 66 ms cutoff can admit a bad frame after extending
vertical blanking. This test does not establish a minimum safe wait for
other sensor modes, clocks, temperatures or units.

## What a shorter wait saves during actual scans

A second temporary build (`0bf20baf3b3153c5`) timed each completed
control change from the end of the readbacks to the accepted RAW
slot. The [24 ScanView runs](../../evidence/camera-sc3336-settle.csv)
alternated 80 and 72 ms in pairs, then reversed the scene order.
The cases used panel levels 255, 32, 24 and 20, including the
72-tick motion at 24. The second pass rotated the deck by three
symbols and delayed launch by an additional 17 ms.

| Wait | Changes followed by a captured frame | Frame arrived under 80 ms | Mean delay | Verified scans |
| ---: | ---: | ---: | ---: | ---: |
| 80 ms | 82 | 0 | 89.74 ms | 6/12 |
| 72 ms | 96 | 4 | 89.21 ms | 7/12 |

Counts include the initial arm. A final submission with no subsequent
frame contributes no delay. The shorter wait caught an earlier frame
on just four occasions. The sampled timing distribution of real scans
is very different from the deliberately dense phase sweep above.

[Panel measurements](../../evidence/camera-glare-fields.csv) before
and after (`settling-pre` and `settling-post`) also show different
lighting. Peak black-field luma rose from 65 to 115. Mean gray-24
minus black Cb fell from 18.2 to 3.8. The two passes cannot establish
a difference in scan success. Host and device replay agreed with all
13 completed scans and the remaining 11 incomplete traces.

Keep the existing 80 ms guard. No scanner timing, sensor writes or
exposure policy changed as a result of this test.

## Motion blur with a constant exposure setting

Even with the shutter and gain held still, the camera sees a
slow transition when this monitor changes from black to a dim
gray. Shortening the shutter from 30 to 10 ms made the reverse
transition about 11 ms faster at either brightness. Going shorter
gave inconsistent returns. This helps explain the
[directional focus measurements](../app/camera-performance.md#measuring-the-noise-floor)
without attributing all the blur to the lens or the ISP.
In a [paired movement test](../app/optical-sweep.md#which-parts-disappear-during-motion),
holding each symbol still for three refreshes allowed the reader to
recover 12 of 12 messages, compared with two when position changed
every refresh. These times include both display and camera response.

The following are mean 10–90% transition times in milliseconds.
Each cell averages two display cadences, one in each sweep direction.
The [individual results](../../evidence/camera-sc3336-response.csv)
show the variation. For example, at gray 24 with a 10 ms shutter,
the falling edge measured 13.8 and 19.6 ms.

| Shutter (ms) | 24 rising | 24 falling | 48 rising | 48 falling |
| ---: | ---: | ---: | ---: | ---: |
| 30 | 38.2 | 27.8 | 42.3 | 26.4 |
| 20 | 36.4 | 23.6 | 36.6 | 19.4 |
| 15 | 31.1 | 17.4 | 37.2 | 17.0 |
| 10 | 32.2 | 16.7 | 38.0 | 15.5 |
| 5 | 32.8 | 17.5 | 37.2 | 12.7 |
| 2.5 | 29.7 | 12.2 | 36.4 | 17.5 |
| 1.25 | 31.2 | 16.9 | 37.3 | 15.7 |

All 28 trials had slower brightening than darkening. Changing
the bin size from 3 ms to 2, 4, 5 or 6 ms moved an individual
rising estimate by up to 4.1 ms and a falling estimate by up to
8.9 ms. Small differences between adjacent rows are inconclusive.
At 20 symbols/s the entire symbol lasts 50 ms.

The [compressed region sums](../../evidence/camera-sc3336-edges.csv.gz)
cover 10,752 frames. Consecutive ends were 34,508–34,511 µs apart.
All 86,016 cross-checks passed, with at most 7,534 µs spent sampling
a frame. The independently estimated row delay was 25.14 µs
at the median (range 22.02–27.35) versus 24.51 µs from the known
line count. Correlation with the opposite bar was −0.982 to −0.939.
There were no skipped writes among 25,210 host updates. The 49-site
gray-24 minus black field means before and after were 36.8 and 36.9
in Y and 18.1 in Cb on both checks.

```sh
mise run baremetal:camera:response > /tmp/sc3336-response.csv
cmp /tmp/sc3336-response.csv baremetal/evidence/camera-sc3336-response.csv
mise run baremetal:camera:response -- --bin-ms 5
```

### Repeat the moving bar measurement

Use the same board, 2,304 × 1,296 linear mode and scan frame length
of 1,408 lines. The first pilot sampled misaligned groups of packed
RAW10 pixels. It was discarded. The latch test above used 20-byte
spacing and is unaffected. The corrected diagnostic (RAM image
prefix `89f509f1dbdbd7d0`) checked every region with two unpackers.

1. On the 1,024 × 600 panel, draw two 420 × 84 gray bars with left
   edge 174 on black. Keep one centered at y = 140. Move the other
   between y = 300 and 460, holding each position for 13 or 17
   requested updates at 60 Hz. Start capture after 250 or 267 ms
   respectively. These are host writes without a vsync guarantee.
2. Hold the requested product of lines and Q7 gain at 4,386,816
   for gray 24 and 1,096,704 for gray 48. Check the manual settings
   after five preview frames. Extend blanking, clear stale status
   and discard five fresh ends. Collect 384 consecutive alternating
   RAW slots from the next end. Reject receiver faults, overruns,
   any skipped host writes or a failed sum comparison.
3. In each completed slot use these eight (x, y) anchors in order.
   The first five look at the same panel height along the moving
   bar. The other three monitor the fixed bar, the black gap and
   the opposite position.

   ```text
   (1159,326) (1098,499) (1035,675) (972,854) (908,1037)
   (1357,792) (1200,735) (714,557)
   ```

4. Sum 16 rows starting at y − 8 and 80 columns starting at
   `(x // 16 - 2) * 16`. In each 3,072-byte row, unpack five
   groups of 16 pixels, consuming five little-endian words per
   group. Independently read the two bytes at byte offset
   `(column * 10) // 8`, shift by `(column * 10) % 8` and mask
   to ten bits. Both paths include all Bayer phases. Only sums
   and timing counters leave the board.

The [analysis](../../tools/optical_response.py) folds the measured
frame-end times at the requested bar period, using the middle
region's first harmonic to locate the bright interval. It normalizes
each region separately with samples over 60 ms from either transition.
It estimates rolling delay by fitting the center of the two 50%
crossings against sensor row before correcting the data.

To combine the five regions, shift each by its row offset times
the measured frame period divided by 1,408. Pool adjacent bins
that violate monotonicity, then interpolate the 10% and 90%
crossings. Each reported width combines the panel, host timing,
optics and sensor integration. The RAW tap excludes downstream
ISP filters and QR decoding. These widths do not predict latency
on a different display or with a printed code.

## A fixed panel still modulates exposure

One stationary patch in a 29 fps camera stream showed a slow
brightness pulse. Across the five regions the phase advanced by
almost a full cycle in about 17 ms of rolling readout. Together
these observations are consistent with optical modulation near
**60.04 Hz**. An apparent 2.09 Hz pulse alone cannot identify the
source. It is also unsafe to infer the mains frequency from this
measurement.

The fixed test used the same corrected RAW probe and positions.
Display all three bars simultaneously, write once, verify the
framebuffer, wait 300 ms and collect 256 consecutive frames. Repeat at
gray 24 and 48 for 14 shutter settings. Round the requested Q7 gain
to the nearest integer for the same target products as before.
Use black at the gray-24 gain as a control at five settings.

[Region sums](../../evidence/camera-sc3336-fixed.csv.gz) and
[per-trial analysis](../../evidence/camera-sc3336-flicker.csv)
are available for all 33 runs.

```sh
mise run baremetal:camera:response -- --fixed > /tmp/sc3336-flicker.csv
cmp /tmp/sc3336-flicker.csv baremetal/evidence/camera-sc3336-flicker.csv
```

For each of the five illuminated regions, remove its mean.
Find the frequency that maximizes their summed spectral power
below half the frame rate. Refine to 1/50 of a Fourier bin.
Unwrap the phase between adjacent regions at that frequency.
Regress phase on row and divide the slope by 2π times the line
duration to obtain `signed_row_hz`. Treat that estimate as unreliable
with little signal, or if adjacent phases differ by more than π.
The last three columns give the mean amplitude at 60.04 Hz, the
same measure on the black gap and the mean temporal standard
deviation of the five regions, all in RAW10 counts.

| Shutter | Lines | Wave at 24 | Wave at 48 | Temporal SD at 24 | Temporal SD at 48 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1.25 ms | 51 | 18.06 | 16.27 | 14.86 | 12.71 |
| 5 ms | 204 | 15.38 | 14.06 | 11.40 | 10.28 |
| 8.33 ms | 340 | 11.37 | 10.29 | 8.30 | 7.39 |
| 10 ms | 408 | 8.93 | 8.13 | 6.63 | 5.90 |
| 15 ms | 612 | 1.76 | 1.60 | 1.96 | 1.53 |
| 15.83 ms | 646 | 0.72 | 0.70 | 1.53 | 1.09 |
| 16.67 ms | 680 | 0.18 | 0.16 | 1.43 | 0.95 |
| 17.5 ms | 714 | 1.11 | 0.91 | 1.59 | 1.13 |
| 20 ms | 816 | 3.02 | 2.68 | 2.61 | 2.14 |
| 30 ms | 1,224 | 1.88 | 1.73 | 1.75 | 1.45 |

Among 16 trials above two counts, the strongest sampled beat
was 2.085–2.090 Hz. Adding twice the measured frame rate gives
about 60.04 Hz. Row phases gave 60.04–60.95 Hz independently of
that choice of alias. The black gap had at most 0.62 counts of
modulation on those trials. The gray-24 minus black field means
at the two endpoints were both 36.9 Y, with 18.1 and 17.8 Cb.
The 8,448 frames were 34,508–34,511 µs apart within each run.

A rectangular integration window predicts an amplitude proportional
to `abs(sin(x)/x)`, with `x = π × 60.04 × lines / 40800`. A separate
least-squares scale through the origin over all 14 shutter values
gave 17.97 and 16.33 counts for gray 24 and 48. The RMS residuals
were 0.17 and 0.11 counts. The minimum around 680 lines matches
a full optical cycle on this panel.

The [60 Hz lighting setting](../../../reverse-engineering/rkaiq/AE.md#runtime-flicker-quantum-selection)
uses 340-line steps. At 340 lines the panel wave is substantial.
At 680 lines most of it disappears, while a moving edge still
blurs and independent noise remains. In the
[moving QR comparison](../app/optical-sweep.md#comparing-a-full-optical-cycle-with-shorter-shutters),
680 and 408 lines recovered 290 and 291 symbols respectively,
yet only four of eight traces at 680 lines could reconstruct the
message, versus six at 408 lines. A low standard deviation on a
fixed patch alone cannot select a scanner default.

## Why the same panel can look like 60, 71 or 81 Hz

A rolling sensor sees rows at different times. A panel can also update
its own rows at different times. With the tilted panel on this stand, a
straight line down the sensor crosses many panel rows. Measuring flicker
from that line alone can give the wrong shutter recommendation.

Three paths sampled **the same frames**. The predictions below use
the independent [panel marker maps](../../evidence/camera-sc3336-paths.json)
and assume one scan of the 600 panel rows per optical cycle.
The measured ranges cover the six combinations of gray 24 or 48 and
204, 340 or 408 shutter lines.

| Sampling path | Panel rows per sensor row | Predicted apparent Hz | Measured apparent Hz |
| --- | ---: | ---: | ---: |
| Along a panel row | 0.00068 | 59.99 | 60.0–60.7 |
| Along a sensor column | −0.15477 | 70.56 | 70.1–70.8 |
| Opposite tilt | −0.30983 | 81.11 | 80.3–80.8 |

The [ten trials](../../evidence/camera-sc3336-geometry.csv) also
include black at 204 and 680 lines and both grays at 680 lines.
The largest coherent amplitude among those controls was 0.351
RAW counts. The smallest across the other trials was 7.025 counts.
A blank frequency in the CSV means the amplitude was below two counts.
The spatial result supports a scanout explanation. It does not
measure a physical refresh interrupt, blanking interval or crystal.

To repeat, use a solid screen at the listed gray and gain. Use the
same capture sequence as the fixed experiment, with 64 frames
and RAM image prefix `2ef2e3cfe546ecdb`. The [region sums](../../evidence/camera-sc3336-paths.csv.gz)
contain three records per frame. For band centers `y = 8, 24, …, 1288`
and path index `k = 0, 1, 2`, use the following 16 × 4 rectangle.
The two unpackers above must agree on all 155,520 sums.

```text
x = 1035 + trunc((1 - k) × (675 - y) × 0.353)
left = 16 × floor(x / 16)
top = y - 2
```

[The replay](../../tools/optical_rows.py) subtracts each region's
temporal mean and projects the time series onto 60.04 Hz. It then
finds the phase slope that gives the largest coherent sum across
the 81 regions, searching 0–160 Hz and refining to 0.1 Hz. For the
prediction, convert the RAW centers to the 640 × 480 field geometry,
invert both endpoint maps and average the two panel-row slopes.
Subtract this slope times the sensor line rate divided by 600
from 60.04 Hz.

```sh
mise run baremetal:camera:response -- --paths > /tmp/sc3336-geometry.csv
cmp /tmp/sc3336-geometry.csv baremetal/evidence/camera-sc3336-geometry.csv
```

A separate [18-trial set](../../evidence/camera-sc3336-bands.csv.gz)
uses a fixed sensor column with larger regions for the
[vendor flicker detector experiment](../../../reverse-engineering/rkaiq/AFD.md).
The RAM download prefix was
`6edbcc8cd9b5d806`. Take all 16 rows of each band and columns
1,024–1,039, summing 256 values. Keep the same static screen, timing
and validity checks. These are scalar band sums, so they cannot
reproduce texture or variation across a full thumbnail.
