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
observed36616 bytes on the first decode, then constant native heap across all
subsequent text/binary/rotation/inversion cases and ten repeat calls.
The compiler/toolchain and resulting archive hashes are recorded in its manifest.

`qr.decode(packed_luma,width,height)` returns raw payload bytes, or `None` for no
valid code. Dimensions are bounded to 640x480 and length must match exactly.
The [application adapter](../app/seedsigner_port/decode_platform.py) passes
the luma plane of a live NV12 frame to `qr.decode_preview`. The C++ shim
contains exceptions. Python allocates the returned bytes only after the C++
stack has unwound. The decoder never prints payloads. The application's
`DecodeQR` model interprets formats and assembles animated fragments.

`mise run baremetal:qr:prepare` regenerates public text/binary QR fixtures using
pinned qrcode8.2. `mise run baremetal:qr:gate` exercises exact bytes, rotation,
inversion, no-code and bounds on the real wired DUT0. This does not establish
optical scanning, original View routing or crypto/wallet correctness.

### Full Pico camera input

On aligned camera frames, the Thumb path reads two adjacent 32-bit words per
LDRD instruction from normal noncacheable memory. The fast scan remains
320×240. Below a reported SC3336 gain code of 2048 (16×), and for ordinary
`qr.decode`, the point sample is the even column of each even row. In a live
Full Pico preview at or above that code the reducer instead rounds the mean of
each nonoverlapping 2×2 cell. Only the private decoder scratch changes.
The full-resolution fallback, LCD and borrowed camera frame always use the
original ISP output. No previous frame is retained.

Run `mise run baremetal:qr:luma` after the C++ toolchain setup. This compiles
the actual reducer for the target CPU and runs the Thumb code under Unicorn.
It compares both paths with simple scalar references, including aligned and
unaligned inputs, extreme values and seeded noise. The web and board manifests
include the reducer header. Optical results and tradeoffs are in
[Full Pico optical measurements](../docs/app/camera-performance.md).

### Proposed Rust and C++ split

For a future refactor, keep ZXing-C++ upstream and move ShieldSigner's
image processing and retry decisions into Rust. These currently span
[preview_luma.h](preview_luma.h), [bridge.cpp](bridge.cpp) and the
[MicroPython binding](../micropython/modqr.c).

Rust would handle downsampling, noise reduction, local thresholding,
region tracking and when to retry at full resolution. A thin C++ wrapper
would make one ZXing call per attempt, catch exceptions and return status,
payload bytes, corner positions and polarity through a C interface.
Keep the existing MicroPython API and Python fragment assembly unchanged.

This would isolate the code we maintain from ZXing upgrades. Before
switching, compare pixel output, scratch memory use and clearing, and
end-to-end scans against the [bench results](../docs/app/camera-performance.md),
including dim and inverted targets.
