# Repeatable Full Pico optical checks

The public bench illuminates a physical camera and runs ShieldSigner's
original ScanView on the development board. The workstation generates the
QRs and checks the result. The Linux monitor host supplies the framebuffer
and USB connection. No card, user wallet, stored image or flash write is
needed. Use only a dedicated development device and public targets.

## Plan on a workstation

```sh
mise run baremetal:camera:sweep -- smoke
mise run baremetal:camera:sweep -- density --repeats 2
mise run baremetal:camera:sweep -- framing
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

Smoke requires a verified route in seven trials and zero reads on the
blank. The other profiles measure the boundary. A clean scan expiry
is a measurement for those profiles. A USB, display, integrity or
verification failure stops every profile. Repeated passes reverse order
and change the pre-scan delay in 17 ms steps. These change the starting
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
   - `baremetal/micropython/optical_scan_gate.py`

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
