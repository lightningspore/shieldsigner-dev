# Bare-metal QR decoder

The native app build links the same ZXing-C++ 3.1.1 decoder used by the Linux
camera path, pinned to commit 287c85df6f961c8efbfb5ffd736cd9457b8b890e.
Upstream: <https://github.com/zxing-cpp/zxing-cpp>. Its Apache-2.0 license and
copyright notices stay with the cached sources in `.tools/zxing-cpp-3.1.1`.
`tools/build_qr.py` makes a disposable copy under `baremetal/build/qr`, disables
non-QR readers/writers and the unused thread link dependency, and uses automatic
scratch vectors in place of TLS. There is one foreground caller, no IRQ decoding.
Upstream binarization/detection/error correction/payload decoding are unchanged.
ZXing lazily retains immutable version/Reed-Solomon tables: the current gate
observed 36616 bytes on the first decode, then constant native heap across all
subsequent text/binary/rotation/inversion cases and ten repeat calls.
The compiler/toolchain and resulting archive hashes are recorded in its manifest.

`qr.decode(packed_luma,width,height)` returns raw payload bytes, or `None` for no
valid code. Dimensions are bounded to 640x480 and length must match exactly.
The [application adapter](../app/seedsigner_port/decode_platform.py) passes
the luma view of a live NV12 frame to `qr.decode_preview`. The C++ shim
contains exceptions. Python allocates the returned bytes only after the C++
stack has unwound. The decoder never prints payloads. The application's
`DecodeQR` model interprets formats and assembles animated fragments.

`mise run baremetal:qr:prepare` regenerates public text/binary QR fixtures using
pinned qrcode8.2. `mise run baremetal:qr:gate` exercises exact bytes, rotation,
inversion, no-code and bounds on the real wired DUT0. This does not establish
optical scanning, original View routing or crypto/wallet correctness.

## Reader boundaries

The [MicroPython binding](../micropython/modqr.c) validates the packed
buffer and obtains a frame number and Q7 sensor gain for the live camera.
The [Rust reader](../src/qr/mod.rs) owns the retry schedule, temporary
buffers, region tracking and confirmation. Each attempt calls a small
[C++ adapter](bridge.cpp) once. Its C interface carries the image geometry,
reader mode, bounded output and result metadata. An empty valid code
returns 1, a miss returns 0, and negative values signal errors. C++ catches
exceptions before returning to Rust. Neither the adapter nor the reader
retains pixels or payloads between calls. The reader can retain one
aggregate edge count while searching a bright scene.

The board and browser use the same reader. The [luma routines](../src/qr/luma.rs)
use 32-byte ARM bursts for aligned camera rows, with a portable fallback.
The 320×240 fast path uses the even column of each even row. At 16×
gain, the live path starts averaging each 2×2 cell. After a hit it
reduces only the region around the four corners, with at least a
24-pixel margin in the reduced plane unless clipped to an edge.

Two consecutive accepted detections in the same resolution supply a
direction. Measure the center of each bounding box in absolute image
coordinates before padding or alignment. On each axis, movement of at
least half the margin adds one step of space in that direction, capped
at one margin. For example, a 16-pixel step to the right with a 24-pixel
margin leaves 24 pixels on the left and 40 on the right before clipping
and alignment. This also works across changing animated QR payloads.
A stop returns to the usual crop. A miss clears the saved center, so the
next hit starts a fresh estimate. No extra reader call or previous image
is required.

Below 6× gain, after one miss on the ordinary luma crop the second
fast attempt covers all 320×240 pixels. A hit there establishes fresh absolute
coordinates. At higher gain and on native and filtered paths, keep the smaller
window for both attempts. Two consecutive misses return every path
to the ordinary search on the next frame. See the [moving-target
measurements](../docs/app/optical-sweep.md#following-a-moving-target).
Coordinates from one resolution never index the other. The full-resolution
fallback and LCD retain the original 640×480 luma. An inverted native
window is corrected only in private scratch memory.

Between 6× and 48× gain (upper bound excluded), a full reduced miss
can immediately try a second contrast source. A blue-lit display under a warm
reflection can retain more contrast in Cb than in Y. The native binding
offers the full NV12 allocation only for a verified live camera pointer
and frame ID. Generic callers supply exactly their packed luma plane.
On a private 2×2 average, compute `clamp(Y + k × (Cb − 140), 0, 255)`.
Use k = 4 below 24× gain and k = 2 from 24× to below 48×. In
[paired camera tests](../docs/app/camera-reader-and-isp.md#chroma-at-high-gain)
the smaller weight recovered more high-gain symbols. Re-evaluate the
weight on the current gain even when following a previously found QR.
Each Cb sample is the first byte of the corresponding interleaved UV
cell. The offset leaves headroom for the extra contrast. The formula
is an empirical reader setting for the lab, separate from LCD color
conversion and the ISP's white balance.

Apply the same smoothing and 15×15 and 17×17 local thresholds as the
fine high-gain pair. Require identical standard QR bytes from both on
the same frame. A confirmed hit tracks the area and method. Two misses,
gain below 6× or gain at least 48× discard color tracking. An initial
failed pair still reaches full-resolution luma. Neither the ISP buffer
nor the displayed preview is changed. This fallback cannot reconstruct
an obscured or saturated symbol.

When no chroma plane is available, a reduced miss from 24× gain can
still try two locally thresholded luma images. From 48×, luma is always
used. Both must return identical standard QR bytes on the same frame.
The first pair uses smoothed 15×15 and 17×17 windows, or the previously
tested unsmoothed 19×19 and 21×21 pair from 48×. A full search still
tries native resolution if either pass fails.

### Searching after a miss

After an exhaustive miss, four cheaper attempts precede the next full
search. Crossing a band boundary during search, skipping a frame or
restarting preview discards this schedule. A hit starts tracking.

| Gain | First retry | Second | Third | Fourth |
| --- | --- | --- | --- | --- |
| Below 6× | 2×2 mean | Subsample | 2×2 mean | Subsample |
| 6× to below 24× | Cb pair | Ordinary | Cb pair | Ordinary |
| 24× to below 48× | Wide pair | Cb pair | Fine pair | Ordinary |
| At least 48× | Wide pair | Ordinary | Fine pair | Ordinary |

Ordinary reduction follows the 16× rule above. Missing chroma replaces
the Cb pair with ordinary reduction. In bright light a small target
can appear between full attempts. On a reduced miss over the whole
frame, sample one horizontal pair two pixels apart per 4×4 cell and
count differences of at least 32 levels. If the count grows by more
than the larger of 16 or half its previous value, try native resolution
on the same frame. A scene change alone can only advance a search.
It cannot produce or validate a QR result.

See the [measurements](../docs/app/camera-reader-and-isp.md) for
thresholds, optical tests and limitations.

The full QR family remains available. A live Micro QR or rectangular
Micro QR candidate also has to decode with a global histogram on the
same image, with identical format and bytes. This reduces exposure to
spurious small symbols during transitions. It can reject a valid small
symbol under uneven lighting. Generic `qr.decode` is unchanged.
An application session has one foreground caller. Stopping preview drops
the retained geometry, budget and diagnostic counters.

## Measurements and checks

On the Full Pico, `qr.scan_stats()` reports the last live decode, or
`None` before decoding, after a generic decode or after stopping preview.
The optional `--meter` output of [camera_light.py](../tools/camera_light.py)
includes these fields in `@@LIGHT_READER` rows when supported.

| Field | Meaning |
| --- | --- |
| frame | Same sequence as `camera.meter()` |
| path | 0 miss, 1 reduced, 2 tracked, 3 both local reads agreed, 4 full resolution |
| readers | Attempted paths as bits 0–3 in the same order |
| calls | Number of ZXing calls, including misses and confirmation |
| format | 0 miss, 1 standard QR, 2 Micro QR, 3 rectangular Micro QR |
| rejected | Micro or rectangular Micro candidates without an exact global-histogram match |
| blue | 1 if the live Cb contrast pair was attempted. With path 3 it succeeded. |
| inverted | Nonzero if the tracked crop or the decoder inverted the image |
| reader_us | Total time across the C++ calls |
| total_us | Rust scan time including scratch allocation, preparation, reads and clearing |

The probe checks every result against the expected public fixture set.
On an unexpected symbol it reports numeric reader metadata, exposure
and gain, then fails without logging the payload. The instrumentation
does not measure application routing or LCD time.

Run `mise run baremetal:qr:reader` for controlled reader tests and
`mise run baremetal:qr:luma` to run the compiled Cortex-A7 routines in
Unicorn against scalar references, including unaligned input and buffer
guards. See [optical measurements](../docs/app/camera-performance.md) for
hardware results.
