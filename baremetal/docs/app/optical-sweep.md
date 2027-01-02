# Repeatable Full Pico optical checks

The application profiles use a physical camera and run ShieldSigner's
original ScanView on the development board. The workstation generates
the QRs and checks the result. The Linux monitor host supplies the framebuffer
and USB connection. No card, user wallet, stored image or flash write is
needed. Use only a dedicated development device and public targets.

## Plan on a workstation

```sh
mise run baremetal:camera:sweep -- smoke
mise run baremetal:camera:sweep -- density --repeats 2
mise run baremetal:camera:sweep -- framing
mise run baremetal:camera:sweep -- tracking
mise run baremetal:camera:sweep -- motion --repeats 2
mise run baremetal:camera:sweep -- shutter --repeats 2
mise run baremetal:camera:sweep -- phase
mise run baremetal:camera:sweep -- panel --repeats 4
mise run baremetal:camera:sweep -- panel-app --repeats 4
mise run baremetal:camera:sweep -- panel-step --repeats 4
mise run baremetal:camera:sweep -- mixed
mise run baremetal:camera:sweep -- timing
mise run baremetal:camera:sweep -- arrival --repeats 2
mise run baremetal:camera:sweep -- exposure --repeats 2
mise run baremetal:camera:sweep -- density --ae-target 16
```

These commands print CSV and never contact the bench. The UR encoder
comes from the attributed [bundled port](../../app/ur-provenance.json).
The deck contains the source parts followed by 12 additional fountain
symbols. The fragment value limits source bytes before UR encoding.
Every QR has four light modules on each side. `modules` includes that
border, `active_px` excludes it. For static grids the fragment setting
is unused and fps is 1.

| Profile | Trials per pass | Purpose |
| --- | ---: | --- |
| smoke | 8 | Address, dim SeedQR, four animated transactions, blank panel and a fresh address |
| density | 24 | Four fragment limits × two levels × 10, 15 and 20 symbols/s at compact sizes |
| framing | 26 | Original large target, 20 px left shift and compact control at both levels, plus two vertical challenges |
| exposure | 16 | Four AE settings for bright and dim 30-byte transactions at 10 or 20 symbols/s |
| mixed | 6 | Independent three-way UR mixtures through the app |
| tracking | 24 | Stationary, 48 px jumps and 144 px jumps at two sizes, two light levels and two rates |
| motion | 20 | Stationary, three smooth sweeps and one six-step arc at two light levels and two symbol rates |
| shutter | 16 | Seven matched shutter and gain pairs plus auto exposure, stationary and moving at gray 24 |
| panel | 18 | Six shutter lengths against stationary, synchronized and drifting motion |
| panel-app | 12 | ScanView with automatic or fixed exposure on a dense stationary deck and two moving decks |
| panel-step | 6 | Three shutters with movement on every display refresh or only between symbols |
| phase | 18 | Full ScanView with a ±72 pixel sweep taking 68, 72 or 76 ticks per cycle at 20 symbols/s |
| timing | 40 | Twenty pairs with the delayed sensor adjustment enabled or disabled |
| arrival | 3 | Repeated blank-to-code transitions at 3, 4 and 11 panel pixels per module, reader only |

Smoke requires a verified route in seven trials and zero reads on the
blank. Mixed requires all six routes. The other profiles measure the
boundary. A clean scan expiry is a measurement for those profiles.
A USB, display, integrity or
verification failure stops every profile. Repeated passes vary order
and pre-scan delay. These change the starting
conditions without synchronizing the sensor to the panel.

## Run on a reserved bench

1. Check [the lab boundaries and display procedure](../proxmox-lab.md).
   Reserve the 1024×600 packed 32-bit framebuffer on **tty8**. Its owner
   must keep it in graphics mode, unblanked and free of other writers
   during the trial. Pause the touch demo or use a dedicated blank VT.
   Leave all other consoles alone.
2. Stage the following trusted files under the same relative paths on the
   monitor host. Use Python 3.10+ with pyserial 3.5, read/write access to
   the reserved display and the development serial device, and a writable
   scratch `baremetal/logs` directory. The usual USB console evidence,
   including the REPL echo, stays there. Keep it private and outside Git.

   - `baremetal/tools/bench_session.py`, `bench_fb.py`, `optical_trial.py`, `usb_console.py`
   - `baremetal/tools/optical_arrival.py`, `optical_map.py`, `optical_tracking.py`, `camera_light.py`
   - `baremetal/micropython/optical_scan_gate.py`, `optical_map_gate.py`, `camera_light_gate.py`

3. Check the USB identity, use the Full Pico development RAM image with
   the app, native display DMA and console enabled, and close any serial
   terminal. Run the sweep from the workstation. With both halves on one
   Linux machine this example uses a Python environment with pyserial.

```sh
mise run baremetal:camera:sweep -- smoke --output baremetal/build/smoke.csv \
  --runner python3 baremetal/tools/bench_session.py --serial ss-pico-lcd
```

For a separate monitor host, put a local command after `--runner` that
executes the same Python session there. Its standard input is one JSON
request containing generated grids, public hashes and numeric settings.
Its standard output must contain only the single JSON reply. It must
propagate failures. The host constructs the USB program from its staged
checkout. Keep both checkouts at the same revision. The optional output
file must be new and its parent must exist. Completed rows are flushed
as the sweep runs.

4. The runner saves the previous panel in memory and restores it while
   tty8 is still active. It never switches VTs. Resume the previous
   owner after the runner exits. The checks interrupt the interactive
   board app, leaving the development REPL ready. Restart the app after
   testing. A hard USB timeout can leave an active scan until interrupted.

## Interpret the CSV

A source write is a framebuffer write with exact readback. Counts cover
the entire playback interval including setup. Skipped slots invalidate
the trial. This check cannot see the panel refresh or measure the light
received by the sensor. Gray 24 and 255 are digital values on this
specific panel. Record ambient changes and repeat baselines.

`app_ms` spans entry to the final route or cleanup. The application
budget is checked after unsuccessful attempts. `first_hit_ms` includes
startup. `hits` includes repeats. `distinct` counts observed deck entries,
including redundant symbols. The decoder's unweighted progress estimate
can reach 99% before enough independent parts have arrived. Only a
verified final route and full expected digest count as completion.

`attempts_s` is 1000 × (attempts − 1) / span_ms from the first to last
application attempt. It is empty for single reads. `lcd_paints` counts
completed display submissions separately. A two-attempt result is useful
for time to completion and weak evidence for sustained speed. See the
[bounded gate](camera-reader-and-isp.md#bounded-scanview-checks) for
integrity checks and timeout semantics.

`seen_mask` is a bitset, with bit zero for the first deck entry.
`exposure_lines`, `gain_code` (Q7) and `ae_mean_q8` come from the last
attempt before preview teardown. The meter frame number must match the
attempt count. A final reading can be an early startup value when a scan
takes just one attempt. Use a sustained probe for settled exposure.

## Physical baseline on the reworked Full Pico

[All 82 trial rows](../../evidence/camera-optical-baseline.csv) came
from RAM image `2cb1a26635c07baa3db477d4439fed17fd4df5f7c0668241de60ed045ec08596`.
The first two profiles predate the final-frame snapshot. Blank meter
fields mean unavailable. The observed deck masks for those profiles
were recovered from the same console results after cross-checking
elapsed time, attempts, reads, progress and distinct count. Every trial
had zero skipped source slots and matching LCD transfer counts.

| Profile | Gray 255 | Gray 24 | Black |
| --- | ---: | ---: | ---: |
| Smoke | 4/4 | 3/3 | 0 reads in 12 attempts |
| Density, forward | 12/12 | 3/12 | — |
| Density, reverse | 12/12 | 0/12 | — |
| Framing | 10/14 | 0/12 | — |

Room lighting changed during this investigation. The exact transition
time is unknown. The dim results in this table cannot rank fragment
sizes or speeds. On the 30-byte gray-24 deck at 20 symbols/s, one
partial run recorded 59 matches in 159 attempts. Replaying its 17
distinct symbols in deck order with the bundled UR decoder left
source parts 5 and 7 unresolved. Adding any one of symbols 5, 7, 13,
15 or 19 completed that replay. Progress had reached 99%. The mask
does not preserve receipt order or explain why those symbols were missed.

At gray 255, three of four large sizes missed every attempt at x = −128.
Moving the same decks 20 pixels left completed all four, as did keeping
x = −128 and using the compact sizes. The 429 px code at y = −32 had
zero reads in 30 attempts. At y = +32 it completed in 1928 ms. These
positions are relative to the center of this particular panel and mount.
Each framing cell was run once.

## Measure alignment and reflections

The same reserved bench can measure its geometry without exporting a
camera frame. Include `baremetal/tools/optical_map.py` and
`baremetal/micropython/optical_map_gate.py` on the monitor host for both
commands. NumPy is needed only on the workstation for the fit.

```sh
mise run baremetal:camera:map -- --runner python3 baremetal/tools/bench_session.py --serial ss-pico-lcd
```

This command shows a grid, then uniform levels 0, 24, 32 and 40. Keep
the mount and room light steady for all five displays. The board measures
only marker centroids or 49 Y, Cb and Cr patch averages. The previous
panel is restored after each trial. Repeat the entire sequence after a
lighting change. The report is JSON.

The 600 px pattern at x = −128 has a 5×5 lattice at 120 px spacing.
The larger central square and an off-grid marker identify the positive
directions. At 300 lines and gain code 128 the Pico thresholds every
fourth sample in both directions, drops connected components touching
the frame edge and reports the centers. The workstation requires all
nine inner markers, at least twelve total, a unique orientation, a
full-rank projective fit and a maximum residual of 12 camera pixels.
These limits are for this mount. They cannot account for all lens
distortion. A few pixels near an edge are an uncertain prediction.

To project a panel location use `optical_map.project(matrix, x, y)`.
The model uses (x − 384) / 120 and (y − 300) / 120. For the 7×7 grid,
panel x runs from 204 to 564 and y from 120 to 480 in steps of 60,
in row-major order. For each uniform level the gate fixes 1224 lines
and gain code 1450, skips six frames and averages a 7×7 patch at
two-pixel intervals on six more. The firmware still runs white balance.
Compare Y at 24 and 0 at the same point. The difference is a local
display contrast estimate in processed camera levels. It is neither
a lux measurement nor a calibrated reflectance.

[Numeric field measurements](../../evidence/camera-glare-fields.csv)
use the first fit for the lamp, adjustment and shaded series. The last
series refits the markers. It found 21 with 2.51 px RMS error and 5.92 px
maximum error. The first three runs used the same patch algorithm in a
temporary probe, with the earlier fit rounded for sampling.

| Field series | Highest black-panel Y | Minimum Y difference | Mean Y difference |
| --- | ---: | ---: | ---: |
| Lamp on | 165 | 7 | 24.8 |
| Adjustment in progress | 122 | 12 | 34.4 |
| Shaded | 73 | 21 | 41.5 |
| Shaded, fresh fit | 68 | 25 | 41.9 |
| Shutter sweep, before | 65 | 21 | 37.1 |
| Shutter sweep, after | 116 | 14 | 37.2 |
| Shutter sweep, recheck | 65 | 21 | 36.9 |

The largest reflection was along the left side of the original target.
Shading the panel improved the weakest patch substantially. Physical
position and lighting remain important even with the color fallback.

See [the room-light experiment](camera-glare.md) for same-frame reader
comparisons, application results and limits of the Cb contrast fallback.

## First read after a blank panel

The arrival profile measures the live reader independently of ScanView,
transaction assembly and LCD painting. Use the same bright panel and
geometry as the 30-byte deck. For 1.2 s show solid white, then play
symbols 13–24 at 10 symbols/s for 1.2 s. Repeat this cycle throughout
240 preview attempts. The bench checks frame readback and skips, and the
board checks every decoded symbol against the public deck. The host
rejects any reported match from the hidden half of the deck. The 30 s
budget is a USB timeout allowance for this fixed-length probe.

A 20×15 grid in the center of each captured frame estimates p05 and p95.
The onset estimate is the first frame with p05 below 60% of p95 after six
clear frames, provided at least four of the next eight frames including
that one meet the same test. Ignore incomplete 500 ms observation windows
at the end. Measure from the start of decoding that first frame to the
first match, counting a timeout as `miss`. A run without any measurable
transitions fails. Aiming, ambient light and glare affect this heuristic.
It can miss an appearance, so check the arrival counts as well as the
delays. These are camera-side estimates. They exclude panel refresh,
sensor acquisition of the first visible frame and startup.

[Two passes with reversed order](../../evidence/camera-optical-arrival.csv)
on firmware `72e3d6f` measured 18 appearances in 1440 attempts. All 18
produced a match within the window. The 99-pixel target took 21–23 ms,
the 132-pixel target 7–28 ms and the 363-pixel target 9–53 ms. Widths
exclude the quiet zone. No source slot was skipped. A larger target
can be caught mid-update and is not guaranteed to decode sooner.

## Choosing a scan exposure for the bench

The exposure profile compares the calibrated automatic exposure curve
(`ae_target=0`) with fixed AE setpoints 16, 24 and 32. A fixed setpoint
still leaves the camera in control of shutter and gain. Low values can
shorten exposure or reduce analog gain. This also darkens the preview
and may reduce useful contrast for paper or dense targets. The room,
display and the time of the first QR hit affect the actual exposure.

For a separate comparison, pass `--ae-target 16` before `--runner` on
smoke, density or framing. Omit it to leave the session settings alone.
The bench only accepts 0 or integers 8–200. The checked ScanView gate
saves the old setting, sets and verifies the temporary target, checks
it again at the final camera frame and restores it on teardown. A stale
runner that ignores the request cannot supply a valid confirmation.
A failed or interrupted USB session still warrants a settings check.
Re-stage the gate and tools as a set when upgrading. No change to the
normal camera calibration or persistent configuration is needed.

The [first two passes](../../evidence/camera-optical-exposure.csv) used
firmware `72e3d6f`, a shaded monitor and 30-byte public transactions.
All 32 trials used a 6500 ms cooperative scan budget and had zero
skipped source slots. Each cell counts complete digest-verified scans
out of two. The second pass reverses the order and adds 17 ms settling.

| Panel gray | Symbols/s | Calibration | Target 16 | Target 24 | Target 32 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 255 | 20 | 2 | 2 | 2 | 2 |
| 24 | 10 | 2 | 2 | 2 | 2 |
| 24 | 20 | 0 | 2 | 0 | 0 |
| 20 | 10 | 1 | 2 | 2 | 1 |

At gray 24 and 20 symbols/s the two target-16 scans finished in 4478
and 2095 ms. The last observed shutter and gain codes were 816/1481
and 1224/1597. Both calibrated runs ended near 1224/3800 with partial
transactions. Shutter alone cannot explain the difference. Use the
same public fixture and bracket settings before attributing a change
to the reader. This small sample is insufficient to select a new
general-purpose camera default.

### Follow-up at gray 24

[Four more passes](../../evidence/camera-optical-ae-repeat.csv) compared
the calibrated curve with target 16. The 30-byte UR deck, scale 11,
offset (−128, 0) and budget stayed fixed. Use `ExposureScene` and
`measure` from [the sweep tool](../../tools/optical_sweep.py). Start
at 20 symbols/s with calibration, then 16, and repeat at 15 symbols/s.
Reverse those four trials on even passes. Pre-scan delays were 234,
251, 268 and 285 ms. No playback slots were skipped.

| Symbols/s | AE setting | Verified | Median attempts/s | Verified app times in ms |
| ---: | --- | ---: | ---: | --- |
| 20 | Calibration | 0/4 | 16.31 | All partial |
| 20 | 16 | 4/4 | 19.49 | 5987, 4362, 2128, 1912 |
| 15 | Calibration | 4/4 | 17.68 | 1741, 1652, 3463, 5750 |
| 15 | 16 | 4/4 | 19.56 | 4211, 1613, 1655, 3190 |

Including the first two passes, the 20-symbol/s case at gray 24 went
from 0/6 to 6/6. The fastest result with the lower target was more than
three times as fast as its slowest. At 15 symbols/s both settings worked.
These tests used the same panel in one lighting condition. A different
spectrum, camera angle or printed QR still needs separate testing.

### Checking the other densities

[Smoke and density with target 16](../../evidence/camera-optical-target16.csv)
passed 8/8 and 24/24 respectively. The [calibrated pass](../../evidence/camera-optical-shaded.csv)
gave 8/8 and 21/24 on the same firmware. Every source slot was served.
At gray 24 and 10 symbols/s both passes completed all four densities.
Median application time across those four grew from 1314.5 to 2012 ms
with target 16. The lower target also raised the bright 10-symbol/s
median from 982 to 1282.5 ms. The result favors target 16 for stress
testing this dim animation. It does not establish a general speedup.
These two density sweeps were sequential, with the exposure trials in
between. Use the paired trials above for a more controlled comparison.

### Closing light check and missed symbols

After the density tests another field map still fitted 21 markers with
2.51 px RMS error. The weakest gray 24 minus black contrast had fallen
from 26 to 21 and the mean from 41.8 to 37.0. In [two closing pairs and
four rate checks](../../evidence/camera-optical-ae-closing.csv) the
20-symbol/s result reversed. Calibration finished in 3205 and 5312 ms.
Both target-16 runs expired at 99% despite 59 and 60 matching reads.
Counting the original two, the four follow-ups and these two closing
pairs gives **6/8 for target 16 and 2/8 for calibration**. This comparison
excludes the separate density profile.

The 59-read run saw exactly the even-numbered symbols in the 24-entry
deck (`seen_mask = 0xaaaaaa`). Replaying those 12 distinct symbols in
deck order left source parts 5 and 7 unresolved. Any one of symbols
5, 7, 13, 15 or 19 completed that replay. The 60-read run saw 16
different symbols and left parts 4, 6 and 8 unresolved in deck order.
The bitmask cannot reconstruct receipt order. A phase interaction is
plausible. The data do not identify its cause.

At 19 symbols/s only target 16 completed. At 18 both settings did.
These are individual checks. Keep the default camera calibration and
start with 10 symbols/s when the source rate is adjustable. Recheck
across different displays and illumination before tuning a camera
default around one monitor.

## Preserving the order of public symbols

A bitmask loses order, repeats and the distance between reads. New
application trials also return `symbol_trace`. Each character represents
one call to the application image decoder. A dot is a miss, A through Z
are deck positions 1 through 26 and a through f are positions 27 through
32. The first position is the first public grid in playback order.
For example, `..A.AB` means six attempts with three matches. The
consecutive-part filter can discard the second A even across the miss.

Only the bounded public bench gate collects this trace. It indexes
against the expected symbol digests before duplicate filtering. The
gate keeps at most 4096 one-byte positions and emits the string after
camera and display cleanup. It never records scanned bytes or pictures.
The host checks the trace against the frame count, hit count, distinct
mask, deck bounds and final match on completion. Re-stage both the
monitor host and the gate before the next run. Older CSVs remain useful
for comparing counts. They cannot establish arrival order.

[First ordered capture](../../evidence/camera-ordered-baseline.csv)
used the loaded firmware from `72e3d6f` with the updated gate. All eight
smoke checks passed. Of 16 exposure trials, 12 completed and four
expired with partial data. An empty AE target field means the gate
left the active camera settings intact.

## When all the necessary symbols have already arrived

A UR fountain symbol can carry a single fragment or a mixture of several.
Twelve distinct symbols can still carry only eleven independent pieces of
information. Conversely, a set of twelve mixtures can be sufficient even
if none reveals a single fragment on its own.

The [scanner adapter](../../app/seedsigner_port/ur_assembly.py) keeps one
independent equation per pivot. Each equation has a bit mask of positions
and a fixed-width payload. Reducing on arrival both ways means a scan can
finish as soon as every column has a pivot. Progress counts independent
equations, so repeats cannot inflate it. A full message must still pass
the original message CRC before the app can receive it. A failed CRC
clears assembly state for a retry. CRC checks transport integrity only.

This is local to the scanner's UR decoder dependency. Bytewords, CBOR,
fragment selection, the sender, the pinned UR2 sources and ZXing stay
unchanged. The same dependency is frozen into the browser simulator.
The additional coefficient storage is bounded to 512 columns (32 KiB
of dense masks, plus object overhead, pivot keys and the fragment data).
Longer sequences retain the original assembly algorithm and its existing
part-count limit.

```sh
mise run baremetal:camera:replay -- --csv baremetal/evidence/camera-ordered-baseline.csv
mise run baremetal:camera:replay -- --rotations
mise run baremetal:camera:replay -- --csv baremetal/evidence/camera-mixed-assembly.csv
mise run baremetal:camera:sweep -- mixed
```

The first three commands run offline. The rightmost columns compare
host decoders with an independent set calculation over source indexes.
A completion of zero means the trace ended first. The reference can
finish at different points on CPython and MicroPython. For an on-board
comparison append `--gate /path/to/new.py` to a replay command, run
that generated script with the dedicated USB console and require
`@@PASS ur-assembly`. It uses regenerated public fixtures, checks the
exact CBOR digest, and reports the board's two completion positions.
It does not open the camera. The last command plans a live scan series.
Attach the reserved runner as above to execute it.

### Three-way mixture stress test

The [matched physical runs](../../evidence/camera-mixed-assembly.csv)
displayed the same twelve independent three-way combinations from
the public 30-byte encoder at positions 31, 51, 52, 54, 57, 86, 97,
101, 106, 107, 111 and 120. This deliberately omits every simple
symbol. The fixture is a test of the receiver's ability to use mixed
information. It does not estimate success rates for normal wallets.
The run column here numbers the six scenes in each series.

| RAM receiver | Verified in 6.5 s | Observed result |
| --- | ---: | --- |
| Original, `72e3d6f` | 0/6 | All twelve symbols read each time. All six expired at 99%. |
| Scanner adapter | 6/6 | Correct destination and PSBT digest in 1572–6144 ms. |

The phases and order of reads vary on live hardware. Replaying the
six original traces holds optical input fixed. All six are sufficient
by attempts 30, 23, 57, 19, 30 and 50 respectively. The scanner
adapter on the Full Pico also recovered all 14 cyclic starts of
`BCMNOPQRSTUVWX` and its reversal. The original recovered 10 starts
and missed the reversal. Recycling only the even positions four times
still yields 11/12 independent fragments with either receiver.

The candidate's raw firmware SHA-256 was
`d9cd1ddc65ea9805090b28c64ad35995ff7f55371a1a9a1087ea65c43f0217d3`.
On a separate ordinary eight-scene smoke run, seven passed. One gray
24, 10-symbol/s scan read seven symbols, then lost all further reads.
That trace has rank six. No reassembly change can supply missing data.

The [on-device replay table](../../evidence/camera-assembly-replay.csv)
records both completion positions, counting misses, for 48 traces.
Series `rotations` follows the generated order. Series `ordered` and
`mixed` index the data rows of the two CSVs above, starting at one.
The scanner reached the first sufficient read on every full-rank trace
and stayed incomplete on every deficient one. Separate device checks
recovered exact padded blocks at 31, 32, 33, 67, 128, 512 and 513
columns, including the original receiver fallback.

## SC3336 vertical blanking comparison

A repeated half-deck raised a timing question. If the shutter keeps
overlapping the same transitions, can the receiver see more independent
symbols by slightly changing the interval between exposures?

The local kernel reference in `drivers/media/i2c/sc3336.c` sets the
vertical total to active height plus vertical blanking. The captured
30 Hz mode and [bare-metal driver](../../src/camera/sc3336.rs) use
1360 lines (`0x0550`). A temporary Full Pico build increased only the
low byte at `0x320f` during preview and read back both `0x320e` and
`0x320f`. Line timing, the AE profile and the existing exposure limit
stayed fixed. The next sensor initialization reset the total to 1360.
The diagnostic used the original timing to compute line duration and
did not change the period reported by the initial meter. It added no
permanent camera control. RAM download SHA-256 was
`cff67e9c376211c43ea54bda028cce8ab35d8447b89bb487bac13aa025d91c1d`.

[All 42 scans](../../evidence/camera-vts-comparison.csv) used a 5.2 s
application budget, 30-byte fragments, and the scanner adapter. Every
display slot was served. Each end-to-end result matched the independent
rank calculation, including the first possible completion on success.
`vts` counts lines. `trigger_attempt` indicates the request to change
timing after a scan attempt, with zero for the unmodified control.
`median_ms` and `gap_ms` are the median and maximum time between app
attempts. They include decoding, feedback and any omitted sensor frames.

The initial sweep changed timing after the first attempt. At gray 24
and target 16, 20 symbols/s completed with 16, 48 and 96 extra lines.
The control timed out after 49 matches at rank 10/12. With the default
AE curve at gray 24, only 7/16 runs completed across the four timings
and three source rates. Two 96-line runs had no matches. All four
bright controls completed.

The follow-up fixed gray 24, 20 symbols/s and target 16. It rotated
the three settings at each of six starting delays and reversed the
order on the last three passes.

| VTS | Trigger | Verified | Median app time |
| ---: | --- | ---: | ---: |
| 1360 | Leave timing alone | 6/6 | 1831 ms |
| 1392 | First matching QR | 6/6 | 2191.5 ms |
| 1424 | First attempt at or after 850 ms | 6/6 | 2565.5 ms |

Keep the normal sensor mode at startup. The first result did not repeat. These
runs do not isolate panel refresh, rolling exposure, processing gaps
or a particular start phase as the cause of the missing symbols.

### Adjusting the interval during a long scan

The next test left the startup mode alone. A [first series with the
lighter Cb mix](camera-reader-and-isp.md#changing-the-live-fallback-order)
and [12 follow-up pairs](../../evidence/camera-late-blanking.csv) used
the same diagnostic build. At gray 24 and 20 symbols/s, allowing 48 extra
lines after two seconds verified 8/8 then 12/12. Keeping 1360 lines
verified 6/8 then 8/12. Only 11 of the 20 enabled runs actually captured
another frame after the request. Some already had sufficient data.
The diagnostic could write on the last attempt. The application now
waits for an incomplete scan status with positive progress.

[Forty application trials](../../evidence/camera-scan-timing.csv) used
one regular Full Pico RAM image, download SHA-256
`45e25ba75984e33977e447a5d4aa9d33cc504efeb4835ccc1497c977384fd61d`.
Each pair used the same pre-scan delay. The order alternated. The
control hid the timing callback on the scanner's camera instance.
Both arms used automatic exposure, a 5300 ms budget and the normal
live preview. The host confirmed all source writes and both application
route and public digest on every completion. Offline replay matched
the earliest possible completion or incomplete rank in all 40 traces.

| Setting | Gray 24, 30 bytes, 20 symbols/s | Other scenes | All trials with 1408 lines |
| --- | ---: | ---: | ---: |
| Control | 6/12 | 7/8 | 0 |
| Adjustment enabled | 11/12 | 8/8 | 13 |

For the 12 difficult starts the median elapsed time including expired
scans fell from 4524.5 to 2814.5 ms. Among successes alone the medians
were 1939.5 and 2806 ms. A delay change is a recovery measure. A
200-byte scan took 4980 ms with it enabled versus 1355 ms in the paired
control. With independent camera and panel clocks, matching a launch
delay does not guarantee the same optical input. The one enabled
timeout in pair 9 stayed at 1360 lines and reached rank 11/12 on
41 hits. Its final gain cannot tell us the gain at decision time.

The repeatable `timing` profile uses the same 20 pairs. With a current
gate and runner it also records `timing_frame`, `timing_ms` and
`timing_gain` at the single request. All three are zero when there
was no request. The host checks the gain against the programmed
`frame_lines`. An older gate or missing readback fails this profile.
Re-stage the updated files before running it. The [sensor procedure
and meter semantics](camera-performance.md#delayed-scan-timing)
describe the separate physical timing check.

## Following a moving target

The tracking profile reads 96 camera frames per trial. It keeps reading the
public 30-byte deck after the first match and checks each symbol against
the generated hashes. Two slots are shown on one side of center, then two
on the other, repeating for the whole deck. `swing` is the distance in
panel pixels from the usual −128 horizontal offset. A swing of 72 alternates
between −200 and −56. This is a repeatable step in position. It does not
simulate the continuous movement or motion blur of a handheld display.

The motion profile moves the same deck back and forth. The sine sweeps request
60 framebuffer writes per second, holding each symbol for six ticks at
10 symbols/s or three ticks at 20 symbols/s. The center is (−145, 10)
with eight panel pixels per module. A period of 72, 24 or 12 ticks moves
72 pixels each side of center in a complete cycle of 1.2, 0.4 or 0.2 s.
The zero-period control holds position with the same write schedule.
The six-step arc requests 20 writes/s, cycling through horizontal
offsets +72, +36, −36, −72, −36 and +36 relative to center. A short
step sets the direction before the longest step tests the crop.
Each loop contains an integer number of cycles. Repeated passes alternate
order and vary the starting delay. Use the same field map for both ends
of the sweep. A skipped write invalidates a trial. Readback verifies
framebuffer contents only. Panel refresh, rolling shutter and exposure
can still split or blur a symbol before the reader sees it.

The trace records all 96 attempts. The two rates use decode completion
times over the last 48 frames, with 47 intervals. `tail_fps` includes
misses. `tail_matches_s` counts exact public reads, including repeats.
Per-hit reader and non-reader scan times use all successful frames. Sensor
wait, ISP and feedback medians use the second half. These reader-only
measurements omit the GUI, LCD updates and UR assembly. Check actual
application completion separately with smoke, mixed and density.

### Separating display motion from the QR loop

Use the `phase` profile when a dim animation repeatedly misses the
same symbols. It runs the real app, with automatic exposure, the usual
interval adjustment, LCD painting and message verification. The monitor
shows the 24-symbol public UR deck at 20 symbols/s and gray 24. Keep
the 8-pixel modules, center (−145, 10), horizontal swing ±72 pixels,
60 updates/s and 6,500 ms budget fixed.

At 72 ticks per sweep, a symbol always comes back at the same phase
of motion. At 68 or 76 ticks, its next appearance is four ticks ahead
or behind in the sweep. These controls bracket the original speed.
The peak speeds are about 399, 377 and 357 panel pixels/s. This checks
how sensitive completion is to repeat timing. It cannot hold the
instantaneous velocity or camera-to-panel phase constant.

Run all six orders of the three periods, with one initial deck rotation
and launch delay per triplet. `rotation` counts symbols from the start of
the usual deck. The trace still uses the original symbol indexes. The
monitor host keeps just 24 padded rasters and shifts them on demand.
After a deck wrap the sine continues without a jump. The longest
joint loop takes 1,368 updates to repeat.

Use the current host scripts and the usual `--field-map` and `--runner`
options. A partial scan is a valid observation. Check the source write
counts, final rank and verified completion in addition to hits.

The [18 application trials](../../evidence/camera-motion-phase.csv)
on the regular Full Pico build at `4fec566` confirmed the effect.
Each row in the table is a group of six scans. Counts in the last
three columns are medians across all six, including expired scans.

| Motion period in ticks | Verified | Reads | Different symbols | Independent parts out of 12 |
| ---: | ---: | ---: | ---: | ---: |
| 68 | 4/6 | 17.5 | 13 | 12 |
| 72 | 0/6 | 22 | 11 | 9 |
| 76 | 3/6 | 28 | 15.5 | 11.5 |

A 72-tick run returned 41 correct reads and still finished at 75%.
At 76 ticks another run completed with 19 reads. The board and host
agreed on all 18 traces, including the first possible completion
attempt. All 3,860 cyclic starts in both directions agreed with
the independent check. No display writes were skipped in 7,910
updates. The field means at the two endpoints were 37.0/36.9 Y
and 17.9/18.1 Cb above black. Keep both locked and drifting motion
in tests of a shutter change.

### Comparing a full optical cycle with shorter shutters

The `panel` profile tests six fixed exposures at the same requested
brightness. It runs the public reader for 96 attempts with the focus
meter enabled. The separate `phase` profile above measures the
actual app with automatic exposure. Run four passes to cover
rotations 0, 3, 6 and 9 with lead times 200, 217, 234 and 251 ms.
Each pass includes every combination of 340, 408, 612, 680, 816
and 1,224 lines with motion periods 0, 72 and 76. Zero holds
the QR position still while its contents advance.

The requested gain is the nearest integer to 4,386,816 divided
by the line count. The 340- and 680-line cases span half and all
of this [panel's measured optical cycle](../hardware/sc3336-response.md#a-fixed-panel-still-modulates-exposure).
Keep the same geometry, gray level and public transaction as the
`phase` comparison. Update the monitor's bench session and tracking
scripts together. The following command prints a plan. Add the
usual field map, output and reserved runner to capture it.

```sh
mise run baremetal:camera:sweep -- panel --repeats 4
```

The [72 reader trials](../../evidence/camera-isp-panel.csv) used the
regular Full Pico payload from `4fec566`. All 24 stationary traces
contained enough independent parts to recover the message. Each cell
under a motion period counts complete traces in four starts. Moving
reads include repeats across all eight starts, 768 attempts per row.
Completion means replay could recover the exact message within the
96 attempts. The reader kept running after that point.

| Shutter | Gain code (Q7) | 72 ticks | 76 ticks | Moving reads | Mean independent parts out of 12 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 30 ms | 3,584 | 0/4 | 0/4 | 153 | 8.63 |
| 20 ms | 5,376 | 1/4 | 3/4 | 244 | 11.00 |
| 16.67 ms | 6,451 | 2/4 | 2/4 | 290 | 11.25 |
| 15 ms | 7,168 | 2/4 | 3/4 | 296 | 11.50 |
| 10 ms | 10,752 | 3/4 | 3/4 | 291 | 11.75 |
| 8.33 ms | 12,902 | 2/4 | 4/4 | 308 | 11.38 |

At 16.67 and 10 ms we saw almost the same number of reads, but
different parts made it through. Suppressing a uniform patch's 60 Hz
wave is a poor proxy for reading moving codes. Shortening integration
also raises gain. Mean central Y across the moving trials varied from
101.6 to 108.6 despite matching requested exposure products. Four starts
per cell cannot reliably rank the short shutters.

All 23,287 monitor updates ran without a skipped slot. Endpoints changed
from 36.8 to 36.9 Y above black and stayed at 18.1 Cb. The board and
host agreed on the 72 recorded traces. All 13,824 cyclic starts in both
directions agreed with the independent host check. An initial host
comparison mixed up the public message and its digest. We repeated
the interrupted trial and checked every saved row with the corrected
comparison. Three separate 680-line runs checked the packaged profile
on the board and are excluded from the table.

### What finished in the application

The [48 ScanView trials](../../evidence/camera-isp-panel-app.csv)
used the same rotations, launch delays and moving scenes. For a more
demanding stationary control we showed 120-byte fragments at 7 pixels
per module, centered at (−128, 0). The 15-symbol deck still updates at
20 symbols/s. Match the manual exposures to 1,224 lines at Q7 gain
3,900 for that deck and 3,584 for motion. Each setting occupied each
position in its group once. The clock includes preview startup,
the normal application and LCD, and teardown. The 6,500 ms budget
is checked at frame boundaries.

| Setting | Dense stationary | Median stationary time | 72 ticks | 76 ticks | Moving attempts/s, median |
| --- | ---: | ---: | ---: | ---: | ---: |
| Automatic | 4/4 | 1,658 ms | 0/4 | 1/4 | 18.91 |
| 30 ms | 4/4 | 3,703 ms | 0/4 | 3/4 | 21.24 |
| 16.67 ms | 4/4 | 2,343.5 ms | 1/4 | 4/4 | 23.13 |
| 10 ms | 4/4 | 3,574.5 ms | 3/4 | 3/4 | 21.29 |

The 10 ms setting finished six of eight moving scans. The 16.67 ms
setting finished five, all in under 2.8 seconds. With the locked sweep,
one 16.67 ms trial saw 61 valid symbols but only 11 independent parts.
Changing the exposure helped the moving target, at the cost of higher
gain and slower median completion on the dense stationary target.
The automatic arm also ran the normal sensor timing change. All eight
moving auto trials ended at 1,224 exposure lines, gain codes 3,539–3,746
and 1,408 frame lines. Manual exposure held the frame length at 1,360.
Compare the manual arms directly when judging shutter and gain. The
auto comparison includes startup, settling and frame timing effects.
Keep the usual auto exposure for now.

The board and host agreed on all 48 traces and the host checked 7,514
cyclic starts. The field means changed from 36.9/18.1 to 36.8/18.0
Y/Cb above black. All 16,722 monitor writes ran on schedule. The
application preview painted 1,501 frames across 3,757 attempts.
The `panel-app` profile changes preview startup arguments for one
trial and restores the original backend even on timeout. It checks
the final exposure mode and each manual setting. Install the matching
bench scripts and `micropython/optical_scan_gate.py` together.

Four further scans exercised the packaged runner outside the balanced
comparison. The dense 10 ms check expired at two of three parts, while
dense auto completed. The 30 ms locked scan expired at seven of twelve
parts and the 16.67 ms drifting scan completed. Treat the stationary
4/4 counts as small samples.

```sh
mise run baremetal:camera:sweep -- panel-app --repeats 4
mise run baremetal:camera:replay -- --csv baremetal/evidence/camera-isp-panel-app.csv --check-orders
```

### Which parts disappear during motion

In the 72-tick sweep, each symbol returns at the same speed and
location. Count each symbol once per trial if it was ever seen.
From its zero-based deck index subtract `rotation` modulo 24 to get
its slot. Group slots 0, 1, 10 and 11 modulo 12 as fast, 2, 3, 8
and 9 as intermediate, and 4–7 as slow. These are the thirds of
the sine ordered by speed at the middle of each 50 ms symbol.
Each group has eight slots per trial, or 32 across four rotations.
The first and last groups cover the same symbol identities with
the same multiplicities over those four starts.

In the [reader sweep](../../evidence/camera-isp-panel.csv) the
30 ms shutter recovered 0, 7 and 22 of 32 fast, intermediate
and slow slots respectively. The 10 ms shutter recovered 6, 27
and 31. The largest gain came in the middle group. Fast positions
near the center of the sweep were still difficult. At peak speed
a continuously moving target would travel about 11.3 panel pixels
in 30 ms and 3.8 in 10 ms. Each module is eight pixels wide. The
actual panel changes position in discrete steps and takes time
to [change brightness](../hardware/sc3336-response.md#motion-blur-with-a-constant-exposure-setting).

The `panel-step` comparison asks what happens if the monitor holds
each symbol still until the next one arrives. Keep the same 60
updates/s. For symbol slot `j`, replace the three different positions
with the position at tick `3*j + 1` on all three updates. Both arms
use the identical middle raster. Every 96-attempt pair shares the
same shutter, gain, start delay and deck rotation. Alternate which
arm goes first. The control jumps farther at the symbol boundary,
so this tests the timing of displacement. It cannot separate panel
persistence from sensor integration or measure a handheld scan.

In the [24 paired reader trials](../../evidence/camera-isp-step.csv)
all 12 held traces could reconstruct the message, versus two moving
traces. The three speed columns count distinct slots seen out of 32.
The speed labels always refer to the underlying sine, including when
the symbol is held.

| Shutter | Position changes | Fast | Intermediate | Slow | Reads out of 384 | Complete |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 30 ms | Every refresh | 0 | 9 | 23 | 75 | 0/4 |
| 30 ms | Between symbols | 16 | 21 | 31 | 166 | 4/4 |
| 16.67 ms | Every refresh | 4 | 23 | 28 | 134 | 1/4 |
| 16.67 ms | Between symbols | 26 | 26 | 30 | 199 | 4/4 |
| 10 ms | Every refresh | 4 | 20 | 28 | 124 | 1/4 |
| 10 ms | Between symbols | 29 | 26 | 29 | 195 | 4/4 |

The four [RAWAF detail measurements](../../../reverse-engineering/rkaiq/FOCUS.md)
all increased in every pair when we held position. Mean V1 rose from
298,551 to 397,671. In 11 of 12 pairs the reader saw more distinct
symbols. Mean steady attempt rate rose from 22.2/s to 30.1/s, so
the held traces used less wall time for the same 96 attempts. The
field remained at 36.8 Y and 18.0 Cb above black. All 7,571 updates
ran without a skipped slot. The Pico and host agreed on all 24 traces,
and the independent host check agreed across 4,608 cyclic starts.

Changing position within the symbol had a larger effect here than
the difference between 10 and 30 ms. Short exposure still helped in
the fastest slots. Keep this display stress test separate from a phone
moving in front of the camera. Real displacement moves the whole
screen image without asking its pixels to redraw the same QR at a new
position every refresh.

### Separating shutter time and gain

Use the `shutter` profile with the same field map and runner as `motion`.
It plays 20 symbols/s, three writes per symbol, with a 72-tick sine
sweep and a stationary control. Each arm opens a new preview. The
zero pair selects auto exposure. The seven manual pairs hold the
requested exposure product at 4,386,816 lines × Q7 gain. The gain
code divided by 128 gives the requested multiplier. The meter checks
the camera's control record on **every** frame. This cannot establish
the exact physical integration time or the sensor's quantized gain.
The CSV uses the last 48 frames for the medians of exposure, raw AE
mean, and central Y mean and span (95th minus 5th percentile). The
read counts include all 96 frames, including startup.

The [initial run](../../evidence/camera-shutter.csv) used Full Pico
RAM image `1b03413d56cad354` on one reworked board. These measurements
used the existing light gate and the public deck before the same
settings were packaged into `shutter`. The field map predicted 44 px
of active margin at the worst point. No source slots were skipped.
Use `mise run baremetal:camera:replay -- --csv baremetal/evidence/camera-shutter.csv`
to check which traces contain enough independent parts.

| Requested shutter | Gain | Moving hits | Moving rank / 12 | Stationary hits | Stationary completion frame |
| --- | ---: | ---: | ---: | ---: | ---: |
| Auto | Auto | 28 | 8 | 79 | 23 |
| 30 ms | 28× | 14 | 6 | 53 | 46 |
| 20 ms | 42× | 27 | 10 | 78 | 18 |
| 15 ms | 56× | 39 | 11 | 57 | 46 |
| 10 ms | 84× | 45 | 11 | 63 | 19 |
| 5 ms | 168× | 28 | 9 | 64 | 19 |
| 2.5 ms | 336× | 14 | 5 | 53 | 24 |
| 1.25 ms | 672× | 2 | 2 | 18 | — |

The middle settings recovered more moving frames, yet every moving
trace fell short of a complete message. Each deck loop lasts as long
as the motion cycle, so the same parts repeatedly pass through the
fastest portion. The stationary run also lost detail at the shortest
exposure. This sweep measures the whole reader, including gain-aware
preprocessing. Compare stationary controls and check completion on
the device before changing an exposure policy.

### Checking shutter results against RAWAF and room lighting

The current `shutter` runner also enables the [independent focus
meter](camera-performance.md#measuring-motion-blur-on-the-full-pico)
and checks all 96 measurement records. Restage the runner and gate
together. The focus and AWB columns are second-half medians. The
other profiles keep the ordinary preview settings.

The [first instrumented repeat](../../evidence/camera-focus-shutter.csv)
on RAM build `9a2655dd70a30ac2` exercised 3,072 frames. Every trace
agreed with both host decoders, independent equation rank and board
replay. Only five traces completed. Do **not** pool the two passes
for a shutter comparison. Between trials 11 and 12 the median raw
AE mean jumped from 8,450 to 12,073 in Q8 units despite the matched
exposure product. Alignment held within about a pixel at the field
center, but the [uniform fields](#measure-alignment-and-reflections)
show a local reflection. Mean gray-minus-black Y stayed near 37
while mean Cb difference fell from 18.1 to 5.7. A later measurement
returned to 18.1. Check both spatial minima and chroma when a run
changes abruptly.

### Shorter exposures during a partial scan

The [24 application scans](../../evidence/camera-shutter-app.csv) used
a RAM-only experiment based on `4fec566` (download `b66dcaa3725984c3`).
The usual scanner, preview LCD, message assembly and 6,500 ms cooperative
budget ran together. The screen showed the public gray-24 deck at 20
symbols/s with the 72-tick sweep above. Rotate the deck by 0, 3, 6 and
9 positions relative to the motion on four successive passes, start at
200 ms plus 17 ms per pass after the first and reverse the order of
the six settings on alternate passes. Assembly always uses the original
symbol numbering. Every source slot was written.

All 24 scans triggered the normal delayed switch to 1,408 lines per
frame. With a nonzero cap the test firmware limited subsequent long
exposures for that session, including a held exposure. It scaled Q7 gain
by the old-to-new line ratio, rounded to nearest, to keep the requested
brightness approximately constant. The table counts attempts after the
request, including the settling period. A scan ends on completion, so
the denominator varies.

| Limit | Matches after request | Final independent pieces by rotation | Verified scans |
| --- | ---: | --- | ---: |
| Normal, 30 ms here | 85/377 | 9, 10, 11, 6 | 0/4 |
| 816 lines, 20 ms | 103/263 | 11, 11, 12, 12 | 2/4 |
| 612 lines, 15 ms | 82/288 | 8, 12, 11, 12 | 2/4 |
| 408 lines, 10 ms | 80/295 | 11, 9, 12, 10 | 1/4 |
| 340 lines, 8.3 ms | 47/234 | 9, 9, 12, 10 | 1/4 |
| 204 lines, 5 ms | 58/305 | 5, 7, 9, 12 | 1/4 |

The Pico and host replayed all seven completions at the same attempt
and left the other 17 incomplete. The starting rank at the timing
request ranged from 1 to 11. White balance also varied. At 20 ms one
success already had 11 pieces before the switch. Four starts per
setting are too few to choose an automatic cap. These results leave
the scanner's shutter policy unchanged.

```sh
mise run baremetal:camera:replay -- --csv baremetal/evidence/camera-shutter-app.csv
```

### Check framing before measuring motion

Supply a recent alignment measurement to estimate clearance for any
profile. The planning step below only reads the local map. Take a new
measurement if the camera or monitor moves.

```sh
mise run baremetal:camera:sweep -- tracking --field-map /path/to/map.json
```

The sweep projects each corner at both horizontal extremes, using the
same integer placement as the framebuffer. `active_clearance_px` is the
smallest signed distance to an edge of the 640×480 sensor image.
`quiet_clearance_px` also includes the four light modules around the QR.
A negative result predicts clipping. Small positive values near the
alignment residual are uncertain. These estimates do not model lens
distortion, focus or illumination. A negative value is useful evidence
for a boundary test, so the runner still executes the requested scene.

The first twelve scenes use the original 11 panel pixels per module
centered at offsets (−128, 0). The next twelve use 8 at (−145, 10).
Both sets include stationary readings at the same size and placement.
The smaller group tests whether the reader can recover from the same
displacement with both endpoints in view. Compare margins within a
geometry since a change in size or position also changes the image.

### How far can the tracked crop shrink?

[32 reader trials](../../evidence/camera-tracking-margins.csv) on the
reworked Full Pico used a temporary RAM build of the reduced reader at
`a6cb8d5`. The only switch changed the margin around the last decoded
corners in the half-resolution image. In order of `margin_test` 0–3, the
margin in reduced pixels was the larger of the following values.

| Mode | Minimum | Longest detected side divided by | Bright hits / 96 with a 48 px jump at 10 symbols/s |
| --- | ---: | ---: | ---: |
| 0 (current) | 24 | 10 | 80 |
| 1 | 16 | 12 | 67 |
| 2 | 12 | 14 | 49 |
| 3 | 8 | 18 | 48 |

Modes rotated within each scene. All 3,072 attempts used the same compact
24-symbol deck. The source reported zero skipped slots. At gray 24 and
10 symbols/s without movement, the two median hit costs (reader and
remaining QR work) fell from 15.01 and 8.13 ms in mode 0 to 14.25 and
6.38 ms in mode 2. The attempt rate was already close to the sensor
limit. At 20 symbols/s on the same dim target, mode 0 saw all 24 symbols
and mode 2 saw 21. With a 144 px jump in bright light even the current
margin saw only 12 symbols. One trial per combination cannot establish
a stable timing advantage. Keep the current margin. Reacquisition after
a large displacement deserves a separate test.

### First miss on a moving QR

[64 follow-up trials](../../evidence/camera-tracking-recovery.csv)
used the [measured projection](../../evidence/camera-tracking-map.json)
from 21 markers with 2.51 px RMS and 6.29 px maximum residual. The
temporary RAM build was based on `c88063e` with a selector for the
four reduced-image policies below. Its download SHA-256 was
`e6ff74bd6b522f40cdec189613bd71aa2f80672e69fe99e72b834eaeeefb10b6`.
Each run used 96 frames. All 6,144 attempts used public targets with
zero skipped source slots. The two group columns count reads of
positions 1–2 and 3–4 in each successive group of four, respectively.

At the original size and ±72 horizontal displacement, one corner of
the second position projected 26.75 pixels beyond the sensor edge. Of
1,536 attempts across settings, all 458 hits belonged to the first
position. Widening a crop could not supply the missing image. At the
smaller size, minimum predicted clearance rose to 44.02 pixels for the
active QR and 9.45 for its border. Now the 1,536 attempts produced
467 and 441 matches at the two positions.

| Mode | Action during tracking | Bright 10/s | Bright 20/s | Gray 24, 10/s | Gray 24, 20/s |
| --- | --- | ---: | ---: | ---: | ---: |
| 0 | Keep both retries cropped | 45 | 33 | 53 | 31 |
| 1 | Use all 320×240 pixels after one miss | 71 | 63 | 64 | 46 |
| 2 | Add 48 reduced pixels per side after one miss | 70 | 49 | 77 | 45 |
| 3 | Add 48 reduced pixels per side on both retries | 89 | 56 | 68 | 48 |

These are exact matches out of 96 for the smaller target with a
144-panel-pixel jump. The estimates include repeated symbols. At bright
20/s the first two policies saw 14 and 24 distinct positions, respectively.
Both also matched 64/96 stationary bright frames. Mode 3 adds work even
when consecutive reads succeed.

At gray 24 and 20/s with a stationary target the first comparison favored
mode 0 by 51 to 37. Four further pairs at different starting delays
gave 248/384 and 232/384. The latter won two pairs and lost two.
Keep the wider second attempt only for ordinary luma below 6× gain.
A new hit resets tracking around its own absolute corners. The second
miss still leads to the ordinary search. Keep both filtered retries and
native crops unchanged. The temporary selector is absent from the
application. These trials measure one panel, two fixed positions and
the reader alone. They do not estimate handheld scan success.

## Integrated Full Pico check at 888116b

[38 physical application trials](../../evidence/camera-integrated.csv)
ran on the regular RAM image with no experimental switch. The stand fit
21 markers at 2.51 px RMS and 6.20 px maximum residual. At gray 24,
the 49 fixed-exposure patches had a minimum contrast of 21 camera levels
and a mean of 36.9 over the black panel. The automatic scans used the
calibrated target. No source slot was skipped.

* All eight smoke checks passed, including the blank and a fresh address
  after it. The first address took 496 ms. The dim SeedQR took 803 ms.
* All six independent three-way mixtures verified in 1263–2716 ms.
  The source used the same twelve symbols as the earlier 0/6 series.
* All 24 density trials verified. The table gives application time in
  milliseconds at each fragment limit. Every cell is a single trial.
  Each scan ran with a 6500 ms budget.

| Panel gray | Symbols/s | 30 bytes | 80 bytes | 120 bytes | 200 bytes |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 255 | 10 | 1894 | 1005 | 952 | 611 |
| 255 | 15 | 1648 | 864 | 713 | 823 |
| 255 | 20 | 1527 | 1014 | 923 | 610 |
| 24 | 10 | 2007 | 1439 | 1170 | 1294 |
| 24 | 15 | 1622 | 1011 | 913 | 905 |
| 24 | 20 | 2207 | 1445 | 3393 | 1792 |

Across all 38 trials the application tried 672 frames, matched 403
including duplicates and completed 289 LCD transfers. All 34 multipart
scans returned the expected public transaction and completed on the
first sufficient attempt in independent replay. The Pico also reproduced
all 48 earlier [on-board comparisons](../../evidence/camera-assembly-replay.csv)
exactly. The 512-column boundary and the original 513-part fallback
both passed with public synthetic data.

Requested panel rate, decoder throughput and display refresh differ.
At 20 symbols/s the median across the four attempt rates was 21.57/s
at 255 and 12.50/s at 24. Short scans can have very few intervals.
The 200-byte bright case at that rate finished after just two attempts.
Fewer required pieces can offset slower reading. A single sweep cannot
establish the fastest fragment size or a reliable maximum source rate.

### Recheck every starting frame

Use `--check-orders` with a public sweep CSV to replay all cyclic starts
of each measured trace in both directions on the host. The test keeps
misses and duplicates and compares the first completion against the
independent index-set calculation. A completed payload must match the
original public CBOR. The first and last columns with completion positions
are zero when the recorded symbols are insufficient.

```sh
mise run baremetal:camera:replay -- --csv baremetal/evidence/camera-integrated.csv --check-orders
```

| Evidence file in baremetal/evidence | Orders | Complete | Insufficient |
| --- | ---: | ---: | ---: |
| camera-integrated.csv | 1314 | 1314 | 0 |
| camera-scan-timing.csv | 3516 | 2106 | 1410 |
| camera-late-blanking.csv | 2216 | 1446 | 770 |
| camera-gain-scan.csv | 8058 | 4432 | 3626 |
| camera-vts-comparison.csv | 3700 | 2176 | 1524 |
| camera-timing-repeat.csv | 3448 | 2208 | 1240 |

All 22,252 checks agreed on the first sufficient frame or the absence
of one. These are synthetic orderings of 276 physical traces. Do not
count them as independent camera trials.

### Decision-time gain on the integrated build

[The repeated 40-trial timing profile](../../evidence/camera-timing-repeat.csv)
uses the same 20 paired scenes and starting delays as the first
application comparison. Each control disables only the camera callback.
On enabled scans the measurement gate also reads the gain immediately
before calling the ordinary sensor code. It restores the callback
on exit. The compact 30-byte fixture at gray 24 and 20 symbols/s gave
the following results on this stand.

| Series | Callback disabled | Callback available | Actually programmed 1408 lines |
| --- | ---: | ---: | ---: |
| Initial application comparison | 6/12 | 11/12 | 10 |
| Integrated build | 5/12 | 12/12 | 10 |

In the repeat, ten requests occurred 2092–2162 ms after application
entry, on attempts 24–36 with gain codes 3385–4097. Each programmed
the longer interval and acquired another 4–29 frames before completion.
Both other enabled scans completed without a request. The median
including expiries was 5420 ms for controls and 2840.5 ms with the
callback available. Two of the failed controls had zero matches.
The adjustment requires progress and could not have helped either
given the same input. Compare all starts, including those with no
adjustment. Display phase and exposure are uncontrolled across runs.
The result supports keeping the delayed policy on this prototype.
It does not show how many individual completions it caused.

The eight remaining pairs covered two slower rates, gray 20, denser
fragments and bright scenes. Both arms finished all eight. Two enabled
runs requested a longer interval. Across the entire second comparison
the app verified 20/20 enabled and 13/20 control cases. All 40 live
results matched the independent sufficient-frame calculation. No source
slot was skipped. The two paired application series together verified
23/24 versus 11/24 in the difficult 30-byte, gray 24, 20-symbol/s cell.
Keep 10 symbols/s as a starting point when lighting varies.

### Moving target on the regular build

[Two passes on the final RAM image](../../evidence/camera-tracking-confirmation.csv)
used 8 panel pixels per module, offsets (−145, 10), 96 attempts per
scene and a new marker fit. The second pass reversed scene order with
a different launch delay. The estimated worst clearance for the moving
target was 43.51 camera pixels at the active edge and 9.34 at the border.

At 20 symbols/s the stationary target yielded all 24 distinct positions
on both passes at both levels. With a 144-panel-pixel jump, bright runs
yielded 17 and 16 positions. Gray 24 gave 19 and 19. The bright diagnostic
result of 24/24 positions did not repeat. A faster second look can help
reacquisition, but it cannot establish reliable 20-symbol/s tracking.
The room, panel timing, step motion and target size all matter. Compare
these runs to the stationary controls before making another crop change.

At 10 symbols/s all four moving runs covered the entire deck. The
bright pair matched 65 and 79 of 96 frames. The gray-24 pair matched
48 and 53. This slower rate remains the better starting point when
the target or stand is moving.

### Holding optical input fixed on the Pico

[On-board replay of 74 traces](../../evidence/camera-integrated-replay.csv)
used the 34 multipart rows of `camera-integrated.csv` and all 40 rows of
`camera-timing-repeat.csv`. The row number starts at one in each CSV,
excluding the header and counting even the static rows. Each column
ending in `_done` gives the completing attempt or zero.

The local receiver completed all 67 sufficient traces at their earliest
possible attempt. The original receiver completed 56 by the end of those
same traces. Neither completed the seven insufficient traces. Every
completed message matched the expected public CBOR digest. Successful
live traces stop when the app succeeds, so the original receiver might
have finished given additional frames.

## Predicting one step of QR motion

**Decision.** We removed prediction after the paired trials. The
[current reader](../../qr/README.md#reader-boundaries) keeps the ordinary
margin around the latest detection and the wider second attempt on bright
luma. The motion profiles, replay tools and measurements remain available
for experiments with exposure and blur.

The experiment at `84ed439` expanded the leading edge of the next crop
after two consecutive detections. It kept the previous margin on the
other side and retained only the last absolute center and its resolution
for prediction. The decoder, exposure settings, retry counts and
application stayed unchanged. The raw Full Pico image grew by 456 bytes
against `888116b`.

The practical gain on this stand was small. On identical camera inputs
the experimental crop recovered seven reads in 3,264 frames including
384 stationary controls. Both policies completed
the same 21 of 34 public messages in replay on exactly the same attempts.
Keep the screen steady when possible. A tracker needs two initial reads,
and extra room cannot fix a blurred or split symbol.

### Comparing the same camera frames

The [paired panel trials](../../evidence/camera-motion-paired.csv) used a
temporary RAM build. Two independent reader states consumed each completed
NV12 frame before the next capture. Clearing the saved center before each
baseline read reproduces the old margins. The first reader alternated
on successive frames. Each payload had to match one of 24 public digests,
and simultaneous matches had to agree on the symbol. Counting both reads
slows capture. Use these trials to compare decisions on identical input.

| Panel motion | Frames | Previous hits | Predicted hits |
| --- | ---: | ---: | ---: |
| Stationary | 384 | 225 | 225 |
| 1.2 s sweep | 384 | 129 | 129 |
| 0.4 s sweep | 384 | 20 | 20 |
| 0.2 s sweep | 384 | 0 | 0 |
| Jump between endpoints | 384 | 193 | 193 |
| Six-step arcs | 1,344 | 613 | 620 |

The first 24 trials used eight panel pixels per module and 20 symbols/s.
The next ten used seven pixels per module and a wider arc of ±96 pixels
at 10, 12, 15, 18 or 20 symbols/s. All seven additional reads came from
two wider arcs. The [field map](../../evidence/camera-motion-map.json)
estimated at least 9.19 camera pixels of border clearance on the original
paths and 12.31 on the wider arcs. No source slot was skipped. Each
policy made 3,830 ZXing calls. The median of four stationary trial medians
was 8.57 ms per attempt for each policy.

### Isolating the crop boundary

A second [paired experiment](../../evidence/camera-motion-translated.csv)
kept the panel position fixed. A temporary build translated a private copy
of each live image before either reader ran. The camera continued capturing
the actual changing display, including exposure, noise and partial updates.
Translation added no blur. Both planes moved together by even pixel counts.
The exposed border used luma 232 and neutral chroma. Both states restarted
at each 24-frame boundary.

The four blocks held still, moved vertically, moved horizontally, then
jumped vertically between ±64 native pixels every two frames. The two
moving blocks followed +64, +32, −32, −64, −32, +32. In the reduced
plane that gives a 16-pixel step followed by a 32-pixel step. The latter
crosses the usual 24-pixel margin.

| Symbol rate | Horizontal and vertical frames | Previous hits | Predicted hits |
| --- | ---: | ---: | ---: |
| 1/s | 192 | 98 | 187 |
| 10/s | 192 | 90 | 106 |
| 20/s | 192 | 80 | 82 |

The moving blocks gained 109 individual hits and lost two for a net
gain of 107. Stationary and jumping controls matched exactly at 212/288
and 134/288 respectively. The main benefit appears when a sharp symbol
accelerates across the edge of the crop. These controlled translations
cannot establish a handheld success rate.

### Regular build and replay

The [separate real-time runs](../../evidence/camera-motion-sweep.csv)
used the regular builds, first `888116b` and then `84ed439`. Each had two
passes of the stationary and sine conditions at both symbol rates and
five passes of the six-step arc at 20 symbols/s. Every trial had 96
attempts. The median stationary tail rate was 29.99 attempts/s before
and 29.92 after. In the six-step runs, total hits rose from 359 to 402
but the sum of distinct positions per run fell from 176 to 169. Both
replayed eight of ten complete messages. Different starts see different
panel phases, so the same-frame comparison above is more informative.

In these CSVs `base` denotes the retained crop and `lead` the prediction.
Each trace uses A through X for the public symbol index and a dot for a
miss. The `replay_done` fields give the first attempt at which the scanner
reconstructed the exact public message, or zero if the trace was
insufficient. The paired timing columns report median microseconds per
reader attempt. The translated CSV repeats the source write counts for
the four blocks of each trial. No camera pixels or payload bytes are
stored in the evidence.

Replay the measurements with the public deck on a workstation. The
paired files produce two replay rows per input row, baseline first.
The live completion field stays empty because the reader ran for a
fixed number of frames. The same command accepts new motion sweep CSVs.

```sh
mise run baremetal:camera:replay -- --csv baremetal/evidence/camera-motion-sweep.csv
mise run baremetal:camera:replay -- --csv baremetal/evidence/camera-motion-paired.csv
mise run baremetal:camera:replay -- --csv baremetal/evidence/camera-motion-translated.csv
```

With `--check-orders`, the 248 traces produced 33,792 cyclic starts in
both directions. All agreed with the independent check of first possible
completion or insufficient input. This replays message assembly. Testing
the crop itself requires image input.

### End-to-end checks at 84ed439

The [application trials](../../evidence/camera-motion-app.csv) ran the
regular RAM image with LCD updates and message assembly. All eight smoke
checks, six mixed scans and 24 density scans passed. The smoke group
includes a blank screen that must produce zero reads. Across the density
group the median completion time was 1,159 ms.

For the last 24 trials, a temporary host runner fed the motion profile's
frames to the ordinary ScanView gate with a 6,500 ms budget. It used the
stationary, 72-tick and six-step conditions, both symbol rates and both
light levels. The second pass reversed trial order and delayed launch by
another 17 ms. Each cell below contains two trials at 10 symbols/s and two
at 20 symbols/s.

| Position | Bright complete | Gray 24 complete |
| --- | ---: | ---: |
| Stationary | 4/4 | 4/4 |
| Six-step arc | 4/4 | 4/4 |
| 1.2 s sweep | 4/4 | 1/4 |

The three incomplete sweeps saw 12 or 13 distinct symbols but only
9, 9 and 11 independent pieces of the required 12. The dim sweep at
10 symbols/s completed once in 4,446 ms. Both attempts at 20 symbols/s
timed out. Holding the screen still is the most useful first adjustment.

The Pico replayed all 58 animated application traces. It recovered the
same 55 complete messages at the same attempt as the live app and left
the same three incomplete. It also matched the host on all 248 fixed-length
reader traces above. Two further 900-frame runs at a reported SPI clock
of 14.23 MHz sustained 29.85 scan attempts/s with 9.98 LCD updates/s
on bright input at 20 symbols/s and 25.69 attempts/s with 9.45 updates/s
on gray 24 at 10 symbols/s. Both ended with every DMA submission complete
and no display error. These results are from one reworked Full Pico.

### End-to-end checks after the ISP experiments

The [regular firmware run](../../evidence/camera-isp-regular.csv) used
the Full Pico build at `4fec566`, RAM download prefix `9a2655dd70a30ac2`.
The temporary diagnostic controls were absent. Three successive preview
sessions disabled, enabled and disabled focus measurements as expected.
The focus, meter, manual, Bayer, open, native QR and preview gates passed.

| Profile | Outcome | Median verified route time |
| --- | --- | ---: |
| Smoke | 7 verified, 1 blank with no matches | 952 ms |
| Mixed | 6 verified | 1,767.5 ms |
| Density | 23 verified, 1 incomplete | 1,396 ms |

The incomplete scan used 120-byte fragments at gray 24, 7 pixels
per module and 20 symbols/s. [Twelve repeats](../../evidence/camera-isp-density.csv)
varied the launch delay from 200 to 285 ms twice. Eleven verified,
with a median of 1,667 ms among successes. Both incomplete traces
reached two independent source parts out of three despite seven
and nine valid reads. The live scanner, host scanner replay and Pico
replay agreed for all 46 animated traces including the two failures.
The older reference receiver missed eight completions in the original
sweep, including all six mixed trials. See the
[mixed receiver comparison](../../evidence/camera-mixed-assembly.csv).
There were no skipped display updates.

At a reported SPI clock of 14.23 MHz, two 900-frame tests exercised
the camera and asynchronous LCD together. Bright input at 20 symbols/s
gave 29.96 attempts/s and 9.99 paints/s. Gray 24 at 10 symbols/s gave
23.26 attempts/s and 9.41 paints/s. All 658 and 1,022 DMA submissions
respectively completed. Both ended idle with no display error or
pending restoration. These are measurements of one reworked board.
