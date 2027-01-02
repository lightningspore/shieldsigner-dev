# What RKAIQ detects as flicker

The pinned library's automatic flicker detector (AFD) looks for
patterns typical of mains lighting. A display can vary strongly at
60 Hz while this detector says there is no flicker. On this bench
the [rolling readout experiment](../../baremetal/docs/hardware/sc3336-response.md#why-the-same-panel-can-look-like-60-71-or-81-hz)
also shows that the apparent frequency depends on the angle of the panel.

Keep the scanner's lighting setting independent of this flag. On the
SC3336 the [60 Hz setting](AE.md#runtime-flicker-quantum-selection)
uses 340-line steps. The [panel experiment](../../baremetal/docs/hardware/sc3336-response.md#a-fixed-panel-still-modulates-exposure)
saw much less variation at 680 lines than at 340. That is useful for
a controlled comparison on this screen. Other light sources and
display technologies can give different results.

## Original instructions and Rust boundaries

The [comparison](scripts/afd.py) uses the pinned ARM binary under
Unicorn. It calls the original Hann window setup and then `AfdProc`
at ELF 0x117870 through normal return. Timing, thumbnail dimensions
and linear mode are supplied directly. Imported allocation, memory
operations, sorting, division and selected math calls use harness
implementations. The comparison includes synthetic inputs and
derived measurements from a single Full Pico.

The diagnostic-only [Rust code](../../firmware/rkaiq-rs/src/afd.rs)
covers two sections.

* **Row signal.** Use two equally exposed byte thumbnails. Each
  accumulator carries the previous row's **mean** into the next
  row sum. Divide by the width and subtract the older result from
  the newer one. Subtract the mean over rows, extend the first and
  last values twice and apply a symmetric five-tap filter. Preserve
  the order of single-precision fused operations. Compare every
  output word at the call to `FindPeaks` at 0x117ade.
* **Final decision.** Use the two extrema records, the FFT length,
  the dominant bin and the strong-peak count from the original.
  Compare the returned flag and frequency words at context offsets
  0x30 and 0x4c. The native code also publishes a frequency on
  rejection. A peakless spectrum on identical input produced zero.

Peak finding, window generation, the FFT and spectral peak ordering
still run in the original library. The Rust decision has those inputs
supplied to it. This check does not implement the full detector,
the AE history or the mapping to a new timing policy. The regular
camera firmware does not run these diagnostics.

### Interpreting the decision

Let `d` be the time in seconds between sampled rows, `h` the number
of rows, `N` the transform length and `k` the dominant bin.

* Form the short and long periods in rows from 1/120 and 1/100
  seconds divided by `d`. The normal pattern check accepts a peak
  or valley count between `round(h / long) - 1` and
  `round(h / short)`, with spacing in `[0.8 × short, 1.2 × long]`.
  With one peak and one valley, twice their separation can also
  satisfy the spacing test.
* Require at most two strong spectral peaks. Bound `k` by
  `floor(100 × d × N)` and `ceil(120 × d × N)`, inclusive.
  The frequency field is approximately `k / (2 × N × d)` Hz.
  The [implementation](../../firmware/rkaiq-rs/src/afd.rs) retains
  the precision and operation order needed at the boundaries.

For the 81-row input with 16 sensor lines per row at 40,800 lines/s,
the original used 128 transform points. The allowed bins were 5–7.
A smooth 60 Hz optical wave typically falls near bin 3. Waves at
100 and 120 Hz gave frequency fields of 49.805 and 59.766 Hz
respectively. The coarse binning and spacing limits explain why
the accepted range can extend beyond the nominal lighting rates.

## Checks against the original

```sh
mise run camera:rust:afd
```

This requires the local reference binary and the project's ARMv7
Rust and Docker setup. The [saved comparison](afd-equivalence.json)
records the binary and band data hashes. Each entry under
`flagsAndTrials` is a pair of counts, flagged first and total second.
Both host and ARMv7 Rust matched all **33,968 filtered rows** and
**804 decision words** on 402 input pairs. The harness reruns the
comparison and checks the saved report. An intentional evidence
refresh uses `scripts/afd.py --arm --write-report` after rebuilding
both binaries with the same dependencies as the mise task.

The 114 synthetic pairs include 64, 81 and 135 rows, different line
rates, two phases, constant fields and deterministic random texture.
At 81 rows both phases passed for the tested optical frequencies
90, 95, 100, 110, 120, 125 and 130 Hz. Neither passed at 0, 30,
50, 60, 80, 150, 180 or 240 Hz.

For the 288 bench-derived pairs, use the
[81-band measurements](../../baremetal/evidence/camera-sc3336-bands.csv.gz)
described in the [capture notes](../../baremetal/docs/hardware/sc3336-response.md#why-the-same-panel-can-look-like-60-71-or-81-hz).
Divide each sum by 1,024 to convert 256 ten-bit samples into
one byte mean, round to nearest even and saturate at 255. Repeat
that byte across a 144-column row. Compare frame indices 0, 7, …,
49 to the frame one or seven positions later. The second interval
is near half a cycle of the observed slow beat.

| Solid screen and shutter | One frame apart | Seven apart |
| --- | ---: | ---: |
| Gray 24 and 48, 1.25–10 ms | 2/64 | 0/64 |
| Gray 24 and 48, 15–30 ms | 3/64 | 2/64 |
| Black, 5 and 16.67 ms | 0/16 | 2/16 |

Repeating one band mean across a row removes horizontal texture.
These counts describe the constructed inputs. They do not measure
the false-positive rate of a complete Linux camera pipeline.
