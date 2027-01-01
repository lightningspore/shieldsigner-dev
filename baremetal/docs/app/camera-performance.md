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
