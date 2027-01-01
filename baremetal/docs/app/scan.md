# Original QR model and cooperative Scan loop

The locked application's `models/decode_qr.py` and `gui/screens/scan_screens.py`
are byte-for-byte identical to the saved source from REF. The preparation tools
check the pinned application commit and repository source guards, retain all 27
QR model classes, and record class/method/output hashes in
`app/decode-qr-provenance.json` and `app/scan-loop-provenance.json`.
Upstream attribution remains in `app/LICENSE.SeedSigner`. The pinned
micropython-lib base64 source retains its author notices and full library license
in `app/LICENSE.micropython-lib`.

`seedsigner_port.decode_qr.DecodeQR` keeps the original classification, fragment
assembly, status and getter methods. Annotations are removed, PayloadAnalysis has
an explicit field constructor, and statuses retain their original integer values.
Dataclass/IntEnum introspection is not supplied. Logging calls that could include
payloads are omitted. The image backend uses existing native ZXing on640×480
luma/NV12. Feature imports load real implementations when used; an unported
module raises FeatureUnavailable, which is propagated before broad parse handlers
can misclassify it as invalid data. No fake crypto or permissive PSBT parser is
substituted. Full general scanning still needs the real seed/embit/UR/encryption
and other dependencies.

The generated ScanScreen._run preserves the original frame/status/completion/
invalid/back loop. NativeScanScreen supplies a foreground camera stream, wrap-safe
elapsed clock, ButtonInput names and cooperative preview metadata instead of
OS threads. It always stops its owned camera in finally. The camera retains Rust
AE/AWB state; consumers finish preview/QR access before fetching the next frame.
The internal stream is fixed 640×480 NV12, not the complete original PIL Camera
API. Left/Right retains the original Scan Back behavior. The older preview-only
demo's center/Key3 exit is a separate adapter.

The original View/Controller now routes Main-menu Scan through this adapter.
Native instructions and fragment progress composite with camera pixels through
LVGL; see [SCAN-OVERLAY.md](scan-overlay.md) for ownership and current gates.
The results below record the earlier model/loop stage, not full app qualification.

## Verified scope

- 44 host tests include whole-original-class comparisons for text/passphrases,
  invalid UTF8, SettingsQR, valid/invalid animated wallet fragments, unexpected
  fragment type changes and original Scan loop completion/invalid/back behavior.
- Real DUT0 and DUT1 native pixel fixtures pass through ZXing → original DecodeQR
  → original Scan loop, including SettingsQR completion, scripted Back and
  missing-dependency error cleanup. Native heap is stable after immutable QR
  lookup tables warm up. Base64 vectors and explicit unavailable-PSBT/UR errors
  also pass. The descriptor fixture is a public string, not a validated wallet.
- Real DUT0 camera/ZXing scan loop processed 7 frames before USB Ctrl-C; DUT1
  camera/ZXing/LCD processed 19 frames in the ten-second interruption test. Both
  returned camera/native heap to baseline; DUT1 restored native Home. This count
  includes startup and is not a preview-only FPS measurement.
- Observer snapshot confirms camera pixels on DUT1 LCD. The first full-resolution
  export timed out; transmission was drained to completion, then missing rows of
  the same retained snapshot were exported without another capture. The decoder
  validated all 480 rows and rejected inconsistent duplicates.
- Optical QR recognition remains unqualified. The operator placed a printed QR in the
  camera frame; native passes did not decode it. Full saved frames contain the
  complete symbol. An initial clipping diagnosis was corrected. The same pinned
  desktop ZXing detects a QR but reports Reed-Solomon checksum failure on that
  snapshot; cropping/sharpening/threshold variants did not recover it. This is
  evidence against an ARM-only failure, not proof of the exact optical cause.
  Images and diagnostic data remain in ignored local logs, not source control.

## Tasks

`baremetal:app:decode:prepare` regenerates the source-derived modules/fixtures.
`baremetal:app:decode:gate` runs public fixtures on wired DUT0; the `:dut1:gate`
variant runs them on the Mini PCB. `baremetal:app:scan:interrupt:gate` checks the
real wired camera. `baremetal:app:scan:lcd:interrupt:gate` checks the actual Mini
PCB camera/LCD for ten seconds, interrupts over USB and restores Home. The tool
rejects LCD output on wired DUT0, which still has its SPI loopback installed.

The latest shared build is app-ui with serial rv1103-dut1. DUT0 is on its own
headless native-ui image. Neither image has been written to SD; cold-power timing,
SD app/assets storage and complete SeedSigner workflows remain outstanding.

## Full-size preview timing · 2026-12-30

These earlier J701 measurements used the [documented 10 MHz SPI profile](../../../docs/MODULE-PINOUT-AUDIT.md).
The 320×240 RGB565 panel takes at least 122.88 ms for one full pixel
transfer at this rate. A 10–15 fps full-screen preview is outside this
budget. Camera acquisition, QR processing and LCD refresh have different
rates. The driver cannot read back physical LCD pixels.

For camera-sized input the ZXing bridge first samples alternate luma rows
and columns into cacheable scratch storage. It tries a 320×240 normal
polarity QR read. Eligible misses retry at 640×480 with the original rotation,
inversion and try-harder settings. Scratch storage is cleared on exit.
Other input sizes retain the original decoder path. The app services idle
cleanup before decoding. It draws after decoder feedback, skips the final
repaint on completion and uses the [asynchronous preview](#asynchronous-spi-preview) on the full Pico.
The synchronous fallback updates the progress widget independently.
During multipart reception it keeps the first image visible while weighted
progress advances. After 600 ms without a change it resumes preview
updates, spaced at least 350 ms apart. Before the first fragment, every
miss still repaints so the user can aim.

The full-size Pico keeps both ping-pong RAW slots running while the
consumer borrows NV12. Changes to exposure or gain require 80 ms of
settling, followed by a fresh frame. A successful live QR read holds
the current exposure for up to 200 ms after that hit. Two consecutive
extreme histograms and a matching large AE proposal can release this
hold early in automatic mode. See [light change measurements](camera-performance.md#recovering-from-a-light-change-during-qr-hold).
White balance and the feedback calculation continue. Stop clears the hold.

For unchanged controls, the driver tracks the earliest possible frame end
using the previous lower bound plus 30 ms and the latest poll with no end
flag. It may take a single pending completion only when its maximum age
is under 14 ms. This leaves at least 16 ms for ISP readout under the
measured 30–40 ms frame period assumption. Otherwise it discards stale
flags and waits for a fresh end. A late poll never becomes the assumed
completion time. If another end is pending after ISP readout, the preview
fails closed. Revalidate these assumptions before changing sensor mode.
The NV12 view expires at the next fetch or stop. Never retain frames in
UI callbacks.

Run micropython/scan_timing.py via the development console on the same
stationary setup, with public QR input. Each row reports start latency,
first sample, then sums for 12 subsequent samples in milliseconds (camera
wait, decode, preview with progress), plus decode hits. The combined test
paints every frame. ScanView uses the scheduling policy above. A single
run per stage measures this bench setup only.

| Firmware stage | Capture wait | Decode | Display | Combined rate | 3 fps animated test |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original 320×240 at 4 MHz | 137 ms | 246 ms | 381 ms | 1.31 fps | 13.026 s |
| 10 MHz and cached two-pass decode | 139 ms | 79 ms | 191 ms | 2.44 fps | 11.009 s |
| Overlapped acquisition and scheduled app | 37 ms | 86 ms | 192 ms | 3.18 fps | 7.386 and 7.944 s |

The final camera-only rate was 10 fps, and capture plus decode without
display was 8.65 fps. The public 12+12 UR fixture at scale 11, offset -150
reconstructed to the expected digest in both final 3 fps trials. At 5 fps
it took 9.279 and 6.778 seconds. A stationary address at scale 13, offset
-145 reached verification in 1.213 seconds. These are single-board samples,
not guarantees of optical or electrical performance.

### Focus check

Use a fixed public QR and constant lighting. Run micropython/focus_meter.py
for ten seconds or prepend DURATION_MS to a temporary copy for a longer
trial. Press any key to quit. The upper bar tracks a three-frame median of
a central patch's short-to-long gradient energy ratio. Green indicates
a decode and orange a miss. Cyan tracks the peak. The score is relative
and can also respond to glare, motion, aliasing or noise. Compare repeated
reads of the same target before changing lens position.

The fixed address decoded on 38/38 samples. With the first UR frame
held still at scale 11, shifting from offset -150 to -128 took the
result from 1/31 to 34/34 even though sharpness was 43 and 42 respectively.
After physical adjustment at -128, the meter stabilized near 105 with
107/107 consecutive successful samples at the end. Camera alignment also
changed. These figures do not isolate lens focus from position.

Repeating the same 3 fps animation at -150 after adjustment took 6.449,
7.106 and 7.069 seconds. In a subsequent pair of trials one took 13.703
seconds and the other 7.139. The combined 12-frame timing sample had
12 hits, 45 ms mean camera wait, 27 ms decoding and 192 ms display
work. Capture and decoding together reached 9.91 fps without LCD writes.
The fully painted loop ran at 3.78 fps. This is independent of the
fragment progress UI's repaint throttle.

### Sustained scanner benchmark

The framebuffer helper defaults to 5 fps to exercise Sparrow's default
200 ms animation period. For comparison with earlier runs specify
`--fps 3`. Use the public UR PSBT at scale 11 and horizontal offset -128.
Run `micropython/scan_rate.py` on the development console. After eight
warm-up frames it measures three consecutive windows of 50 camera reads
and QR attempts. A change counts a successful payload different from
the previous success within that window, including the first hit.
This measures the optical loop without LCD, fountain decoding or routing.
Follow with `optical_scan_gate.py` to verify real transaction reconstruction.

Baseline c0b5dd0 returned 150/150 hits in 15.027 seconds (9.98 fps).
Three ScanView runs took 4.213, 5.271 and 4.035 seconds including startup.

With continuous capture and aligned word sampling, the same benchmark
returned 124/150 hits in 7.944 seconds (18.88 attempts/s). ScanView took
3.964, 3.420 and 3.888 seconds with matching fixture hashes. The discarded
prototype using pending ends sometimes failed during ISP readout.

The Pico's live NV12 path uses `qr.decode_preview`. A success permits
fast-only reads on the next two consecutive preview frames. A third
consecutive miss gets the full-resolution fallback, as do startup, frame
gaps and non-camera inputs. `qr.decode` retains unconditional fallback.
At 64× gain or higher, even a complete miss allows two reduced attempts
on consecutive frames. This [improves aiming in deep shade](camera-performance.md#aiming-in-deep-shade).
A drop below 64× cancels that miss budget.
If a native fallback was needed, fast attempts follow its location at
full resolution, including inverted targets. See the [tracking tests](camera-performance.md#tracking-dense-qr-symbols).
At 48× sensor gain and above, a miss in the ordinary reduced reader
can try two local thresholds. Both must yield identical standard QR bytes.
See the [dim-target results and limits](camera-performance.md#requiring-two-matching-results).
The fast-only budget avoids spending ~100 ms retrying a torn QR during a symbol change.
Two runs with the 5 fps fixture produced 293/300 hits in 10.923 seconds
(27.46 attempts/s, 26.82 successful reads/s including repeats). Individual
50-frame windows ranged from 24.05 to 30.01 attempts/s. Three full
ScanView runs took 3.799, 3.855 and 3.855 seconds and matched the public
PSBT digest. These rates exclude progress and LCD work. The ScanView
times include both.

The optical gate also reports `@@SCAN_RATE` for multipart input. Count
attempts at the original decoder's add_image boundary. Compute the rate
from N−1 intervals between N calls, including camera waits, buttons,
progress, intervening preview writes, misses and duplicate frames.
The paints counter covers full preview redraws only. The separate
ScanView time includes startup, teardown and routing. Check both metrics
and the reconstructed payload. High attempt rates can include many
repeated reads of the same symbol.

For UR PSBT images only, the decoder remembers the most recent fragment
that the original parser accepted as PART_COMPLETE. An exact byte repeat
returns the same status without repeating Bytewords, CBOR and fountain
processing. A different payload goes through the parser. Rejected data
is never cached. Scan teardown drops the cached reference on every exit,
including cancellation and exceptions. No camera view is kept.

### Full-size Pico results after scheduling changes

On 2026-12-30 the RAM-only full-pico-autostart build had SHA256
`72eb99162e467fd3b7f7d0fca5250dc8b7e6c5456fb9ebef69a4d9537a84d99c`.
The on-screen fixture was the same public 12-part UR PSBT with 12
additional fountain frames, scale 11 and horizontal offset −128. Only
the playback rate changed between sets. Application FPS below pools
first-to-last attempt intervals across runs. Total time covers entry
through routing. No physical input was required.

| Source FPS | Runs | App attempts/s | Runs ≥20 FPS | Median total | Total range |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 3 | 3 | 23.59 | 3 | 7.064 s | 6.532–7.088 s |
| 5 | 13 | 23.79 | 13 | 3.929 s | 3.754–4.335 s |
| 6 | 5 | 21.41 | 4 | 3.264 s | 3.054–5.097 s |
| 10 | 5 | 17.62 | 1 | 2.955 s | 2.556–3.021 s |

At 5 fps, the app made 20.67–26.62 attempts/s and painted one or two
full camera images per transaction plus progress updates. The source
changed only five times per second. The higher attempt rate gives
multiple chances to see each fragment. This baseline used synchronous LCD refresh.
At 10 fps the app received fresh fragments faster despite making fewer
attempts per second. This setup does not establish a universal 20 fps
floor or predict results on different phones, displays or QR densities.

Two separate 150-frame acquisition and QR runs at 5 fps took 10.155 s
combined. There were 250 hits including duplicates (29.54 attempts/s,
24.62 successful reads/s). A fixed public address at scale 13, offset
−145 gave 150/150 hits and three correct routes in 1.211, 1.185 and
1.174 seconds. Native aligned and unaligned QR tests, explicit dependency
failure cleanup and four screensaver cycles passed on this board.

A separate 5 fps endurance run extended scan_rate.py to 30 consecutive
50-frame windows. It took 50.011 s and returned 1,468 hits in 1,500
attempts, including repeats. The 5 fps row combines the initial ten
scans with three more after this run. All 26 animated tests matched
the expected PSBT SHA256 prefix, one input, two outputs and destination
view. This checks parsing and routing of public data only.

### Asynchronous SPI preview

The full Pico ScanView uses [PL330 DMA](scan-overlay.md) for the live
image and overlay. The screen continues updating throughout fragment
collection. If another image is already transferring, ScanView drops
the prospective redraw and continues processing input and QR frames.
The older synchronous scheduling measurements above remain a baseline.
Direct calls to `scan_frame` in `scan_timing.py` exercise the synchronous
path. Use `scan_dma_gate.py` and the optical gate for DMA measurements.

On 2026-12-30, RAM image SHA256
`f9d4b140a0c724729d4d3fd1d69b9115df2cb6f5f8b8ef0e38dc00097167db8b`
ran the same public UR PSBT at 5 fps, scale 11 and offset −128.
All 14 scans matched the expected digest prefix, input and output counts
and route. The app made 865 first-to-last attempt intervals in 40.415 s
and submitted 230 full-screen updates. That gives 21.40 scan attempts/s
and approximately 5.69 updates/s. Eleven runs reached 20 attempts/s,
with a range of 19.69–23.49. Median total routing time was 3.925 s
(range 3.434–5.196 s). The synchronous baseline used fewer repaints
and averaged 23.79 attempts/s with a 3.929 s median.

A separate 900-frame camera and decoder test with a live progress overlay
completed 226 transfers in 37.558 s, with 751 successful reads including
duplicates. This excludes transaction parsing. The synthetic DMA test
returned in 9–10 ms and observed completion after 133–134 ms including
composition. Across all tests 474 transfers completed with no controller
error. A simulated cancellation during transfer drained the SPI FIFO,
restored peripheral state and cleared the framebuffer shadow. The tests
observe memory and controller state. Physical panel pixels and electrical
margin require separate verification.

### Paired optical benchmark on the mounted Pico

On 2026-12-30 the [paired gate](../proxmox-lab.md#paired-preview-benchmark)
alternated the synchronous fallback and DMA on one running full Pico.
Each playback rate used six pairs in alternating order (AB, BA, repeated
three times). The same public 24-frame UR PSBT loop ran continuously
at scale 11 and offset −128 on tty8. The camera position stayed fixed.
The starting fragment varied. Each scan stopped at the seed selection
route without signing. The fallback uses a Python forwarding object for
the synchronous UI calls. It exercises the older scheduling policy, so
these figures compare both scheduling and transfer method.

| QR FPS | Preview | Attempts/s | Runs ≥20/s | Full paints/s | Median total | Total range |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: |
| 5 | Sync | 22.77 | 6/6 | 0.42 | 3888 ms | 3821–4723 ms |
| 5 | DMA | 21.55 | 3/6 | 5.80 | 3926.5 ms | 3830–4989 ms |
| 6 | Sync | 21.40 | 6/6 | 0.55 | 3220.5 ms | 3054–4160 ms |
| 6 | DMA | 20.02 | 3/6 | 6.16 | 3020.5 ms | 2988–3322 ms |
| 10 | Sync | 18.03 | 2/6 | 0.91 | 3354 ms | 2889–4055 ms |
| 10 | DMA | 17.74 | 3/6 | 5.63 | 3161 ms | 2392–4499 ms |
| 12 | Sync | 15.60 | 0/6 | 0.95 | 3089 ms | 2528–7323 ms |
| 12 | DMA | 18.77 | 1/6 | 6.15 | 3110 ms | 2356–3194 ms |

All 48 scans matched the expected public digest prefix, one input,
two outputs and PSBTSelectSeedView. The 24 DMA scans completed 294
full preview transfers (counter 63 to 357), with no pending restore,
busy state or controller error at exit. The 24 fallback scans painted
40 full frames without advancing the DMA counter. Rates pool the
first-to-last attempt intervals. Full paints/s is an approximation
over that window and excludes partial progress-only updates.

For this fixture, try 6 FPS for a responsive demonstration. It gave
the lowest DMA median and all six scans finished within 3.4 seconds.
The small sample and varying start phase limit comparisons between
nearby medians. The clearest gain from DMA was sustained preview
updates. No DMA set consistently reached 20 decoder attempts/s.
At 10 MHz, even the pixel data alone for a 320×240 RGB565 frame
takes 122.88 ms to send, so 20 full LCD updates/s cannot be achieved
by overlapping transfers alone.

### Optical check with the touchscreen menu visible

A separate pass used the [touchscreen demo](../proxmox-lab.md#touchscreen-qr-demo)
with the controls rotated 270° clockwise. Each sample was selected at
launch. The mounted camera read both animated PSBTs at 5 FPS, reaching
seed selection in 4298 ms and 3299 ms respectively. The digest prefixes
were `866d61b13e2a65d7` and `03ce7129507c2bfc`. Each had one input
and two outputs. Both used DMA, completing another 29 transfers.

At Large size the testnet address matched demo_fixtures.address() and
reached address verification in 1176 ms. Both numeric SeedQRs reached
seed finalization (1443 ms for 12 words and 1406 ms for 24). Each full
word list matched its public test vector. Tools → Text QR Code → Decode
QR code returned the exact string `SHIELDSIGNER TEXT QR 1`. This was
a single optical check per sample, with no touch input required.

### Full Pico SPI clock sweep

The RAM-only full-pico-autostart image for this test had SHA256
`2d1cbffa0cc1cb68cb30c966d614bf12cc9616e6acde8d797c5f6cab43b01177`.
After `ui.init()`, `display.spi_limit(hz)` accepts a ceiling from
10,000,000 through 15,000,000 Hz on the full Pico. It waits for any
pending DMA transfer, then selects the smallest even divisor that keeps
the clock within the requested ceiling. The return value is the computed
rate in Hz. The next transfer programs the divider. The change affects
commands, synchronous pixels and DMA pixels. This initial sweep image
used a 10 MHz startup ceiling. The PLL and pin drive settings are unchanged.

The [ST7789V timing table, page 43](https://dl.espressif.com/dl/schematics/ST7789V_SPEC_V1.0.pdf#page=43)
specifies a minimum 66 ns four-wire write cycle. The 15 MHz ceiling
uses that as a reference. The exact fitted panel revision, physical
clock waveform and setup and hold margins remain unverified. The SPI interface is transmit only.

Run [scan_spi_gate.py](../../micropython/scan_spi_gate.py) through the
USB console. The 199.2 MHz source produced the following timings for
12 full 320×240 DMA updates at each setting, including composition.

| Ceiling | Divider | Calculated SPI | Full update |
| ---: | ---: | ---: | ---: |
| 10 MHz | 20 | 9.960 MHz | 133–134 ms |
| 11.5 MHz | 18 | 11.067 MHz | 120–121 ms |
| 12.5 MHz | 16 | 12.450 MHz | 108–109 ms |
| 15 MHz | 14 | 14.229 MHz | 95–96 ms |
| 10 MHz repeat | 20 | 9.960 MHz | 133–134 ms |

All 61 transfers completed, including a clock change requested during
the last transfer. Out-of-range requests were rejected.

For the optical comparison use the public 6 FPS ur-psbt target above.
Prepend the following lines to optical_scan_gate.py and alternate the
limit between 10000000 and 15000000 in AB, BA pairs. Restore the
startup limit after the scan (10000000 on the sweep image). Both modes use DMA.

```python
CASE = 'ur-psbt'
FORCE_SYNC = False
import display, ui

ui.init()
print('@@CLOCK', display.spi_limit(15000000))
```

All 12 scans matched the expected transaction digest prefix, input and
output counts and seed-selection route. Each set contains six runs.

| SPI | Full paints | Paints/s | Attempts/s | Median routing time | Range |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 9.960 MHz | 68 | 6.06 | 20.33 | 3127.5 ms | 2921–3356 ms |
| 14.229 MHz | 96 | 7.60 | 19.31 | 3238 ms | 2921–3922 ms |

The higher clock gave about 25% more live preview updates per second.
The data do not establish faster transaction completion. The sweep build retained 10 MHz
as the startup ceiling pending a visual check on the assembled board.

For sustained operation, run [scan_dma_soak.py](../../micropython/scan_dma_soak.py)
with the same target, first as supplied and then with `SPI_LIMIT=15000000`
prepended. This measures camera acquisition, decoding and preview with
progress. It excludes transaction assembly and counts duplicate hits.

| SPI | Frames | Elapsed | Hits | Attempts/s | Full paints | Paints/s |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 9.960 MHz | 900 | 37.555 s | 743 | 23.96 | 226 | 6.02 |
| 14.229 MHz | 900 | 40.121 s | 808 | 22.43 | 301 | 7.50 |

Across the sweep, optical scans and sustained runs, the DMA counters
ended at 752 submitted and 752 completed, with no error, busy flag
or pending restore. The two sustained runs sampled different numbers
of source fragments because they took different amounts of time.

### Full Pico default after visual check · 2026-12-31

The builder reported that the display looked good at 14.23 MHz on
the assembled prototype. The bare-metal full Pico now initializes
with a 15 MHz ceiling, giving 14.229 MHz at the observed 199.2 MHz
source with divider 14. Other board profiles and the Linux FOX_22
configuration are unchanged. This visual check covers one unit.

After UI initialization, use `display.spi_limit(10000000)` for a
temporary fallback to 9.96 MHz and `display.spi_limit(15000000)` to
restore the faster setting. Both SPI test scripts restore the faster
setting when finished. Check `display.status()['spi_divisor']` after
the next display write to verify the programmed divider.

RAM build `14bd8bba4931ec85aef62abc7651666acf64ad7be819c7034ea99830083f3c92`
passed the autostart warning and interrupt gate. The SPI divider read
14 before any clock override. The mounted camera recovered all 24 words
of the public SeedQR and reached SeedFinalizeView in 1340 ms. The
divider remained 14 after the scan.

See [Full Pico optical measurements](camera-performance.md) for reproducible
gray-level sweeps, first-read latency and preview throughput.

### Interrupted animated PSBT scans

During UR PSBT assembly, a camera frame with an unrelated type now counts
as a miss. Cancelling a scan still lets the next scan start with another
type. See the [interruption test](camera-performance.md#recovering-from-an-unrelated-frame)
and [measured source rates](camera-performance.md#animated-source-rate).
