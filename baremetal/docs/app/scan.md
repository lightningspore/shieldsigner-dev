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

The J701 display now uses the [documented 10 MHz SPI profile](../../../docs/MODULE-PINOUT-AUDIT.md).
The 320×240 RGB565 panel takes at least 122.88 ms for one full pixel
transfer at this rate. A 10–15 fps full-screen preview is outside this
budget. Camera acquisition, QR processing and LCD refresh have different
rates. The driver cannot read back physical LCD pixels.

For camera-sized input the ZXing bridge first samples alternate luma rows
and columns into cacheable scratch storage. It tries a 320×240 normal
polarity QR read and retries misses at 640×480 with the original rotation,
inversion and try-harder settings. Scratch storage is cleared on exit.
Other input sizes retain the original decoder path. The app services idle
cleanup before decoding. It draws after decoder feedback, skips the final
repaint on completion and updates the progress widget independently. While
progress is positive, full preview draws have a minimum 350 ms gap after
the previous draw. This reduces contention with decoding during animation.

On the full-size Pico, preview re-arms RAW capture after publishing ISP
statistics. While the consumer borrows NV12, only the two distinct RAW
buffers can be overwritten by the receiver. The next request discards
completion bits from the settling interval after at least 80 ms, waits
for a fresh frame end, stops capture and then runs the ISP. This is
specific to the measured 30–40 ms sensor period. The borrowed NV12 view
expires at the next fetch or stop. Do not retain frames in UI callbacks.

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
