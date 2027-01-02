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
