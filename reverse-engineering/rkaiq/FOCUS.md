# Measuring detail with ISP32 RAWAF

The Full Pico camera has a fixed lens. Its ISP can still measure how
strongly image detail survives capture. RAWAF runs on the full-size
sensor image and supplies four filtered responses per cell, before
the preview is reduced to 640×480. No lens command or extra image
transfer is needed.

## Reproduce the checks

Use the pinned ARM library, runtime and SC3336 calibration in the
local reference cache. The [reference harness](scripts/focus.py)
checks all three hashes before execution.

```sh
mise run camera:rust:layout
mise run camera:rust:focus
mise run camera:rust:statistics
```

The layout check cross-compiles the pinned kernel declarations for
ARM. The focus check executes the original code under Unicorn and
compares against the [Rust statistics reader](../../firmware/rkaiq-rs/src/statistics.rs)
and [register list](../../baremetal/src/isp_focus_table.rs). The last
command exercises the shared AWB buffer fixture separately.

## Evidence from the ARM code

Addresses below are ELF Thumb entries of the pinned library. Buffer
access, smart-pointer storage and the single-ISP selection are supplied
by the harness. Integer division executes in the pinned libgcc. The
two external math calls in shift selection use host log and ceil.

| Entry | Recovered behavior |
| --- | --- |
| `0xedadd` AfUpdateMeasCfgV31 | Reads two windows at context + 0x2958, selects the requested 208-byte table row via config + 0x648, writes AF settings at context + 0x33ac. |
| `0xfb0d1` AfCalcIIRShift | Receives 2,592 samples per cell and mode 1 for the selected windows. All four shift outputs are zero. |
| `0x2c1d3` convertAiqAfToIsp32Params | Writes the 216-byte packed kernel block at params + 0x1c and copies the window into AE3 when AE mode is set. |
| `0x8887d` translateAfStats | Reads measurement bit 6 at 0x32e0 and deinterleaves the 225 cells at 0x1c00 into four contiguous planes at output + 0x398. |

The two calibration rows are tested with window A at (612, 108) sized
1080×1080 and B at (1104, 600) sized 96×96. The harness supplies module
enable, source tap zero and both windows. It checks the complete
packed record for each profile. It does not exercise lens movement,
spotlight selection, BLC compensation or a multi-ISP configuration.

For statistics, 36 synthetic frames each run with four different
measurement masks. The valid cases compare the frame number and
all four sums over the original ARM output against Rust. All 72 valid
and 72 absent cases matched. A disabled block may still contain old
data. The bit must be checked on each frame. The DMA order is V1, V2,
H1, H2, with four little-endian u32 values per cell. The last cell
ends at 0x2a10. A u64 accumulator per channel avoids overflow. The
separate window B registers are outside this comparison.

## Independent metering on the board

The converter requests mask 0x220000 and an AE window change. The
kernel also couples an AE block to RAWAF in that mode. The board
preserves the normal AE grid, leaves AE mode clear, selects no line
interrupts and uses the existing raw tap. It packs the coefficients,
curves, gamma and thresholds of table 1 according to the full ISP32
branch of the pinned kernel's `isp_rawaf_config`. The last of 45 writes
enables RAWAF with 0x100ff. Holding one profile fixed makes comparisons
across gains possible. To regenerate the checked-in table explicitly,
run the harness with `--write-table` using the same environment as the
focus task. Normal builds need no proprietary executable.

Each response depends on contrast, scene content, gain, orientation
and sensor noise. Compare a fixed pattern in motion against the same
stationary pattern at the same exposure. Always include a flat field at
each gain. A high reading by itself cannot establish optical focus.

The [frame alignment experiment](../../baremetal/docs/app/camera-performance.md#does-a-low-focus-score-predict-a-miss)
compares the four responses with 2,592 actual reader outcomes.
Run `mise run baremetal:camera:focus` to replay it from public numeric
samples without the ARM library or a connected device.
