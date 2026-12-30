# Native scan preview and progress

The app scanner now composites camera pixels with the original native LVGL
instruction text, fragment progress bar and added/repeated/missed frame indicator.
It uses the original source scan loop and decoder progress calculation.

`ui.scan_begin`, `scan_frame`, `scan_status`, `scan_state` and `scan_end` own one
scan surface. Each accepted NV12 view is converted synchronously to BT.601
RGB565 in native storage. The full Pico samples all 640 columns at half
resolution. The Mini uses a centered crop. LVGL combines this image with
the original camera widgets. No camera pointer is retained.

On the full Pico, `ui.scan_present` updates pixels and progress in one
composition. It returns 0 when SPI is busy, 1 after accepting the image
or 2 to request the synchronous fallback. The scanner discards a busy
frame and retries with fresh data on the next iteration. No queue builds
up. The foreground polls for completion. Other screens and the direct
`scan_frame` and `scan_status` APIs retain synchronous semantics.

The PL330 channel 0 program reads a dedicated, noncacheable RGB565 copy
at 0x03b00000, separate from ISP statistics, USB and the LVGL shadow.
Its instructions start at 0x03b30000. The only destination is SPI0 TX.
Request 1 paces 75 × 256 bursts of eight bytes. Completion requires a
stopped channel, the exact final source address, empty FIFO and idle
SPI. Normal LCD commands drain any pending transfer. The private copy
is cleared on release. This driver assumes exclusive controller ownership.
A fault or timeout resets that dedicated controller and disables DMA for
the remaining session. Do not share it with a second DMA user.

The RAM loader skips the vendor SPL. On this board a nonsecure PL330
write to the SPI0 FIFO raised FTC bit 17. The full Pico driver changes
only PERI_SGRF FIREWALL_CON2 bit 5 for an active transfer and checks
restoration if it changed the bit. The association was measured on this
board. The public manual does not establish the full scope of the field.
Revalidate before deployment or use on a different boot chain. Keep
experiments on public data. The LCD has no pixel readback on this wiring.

References include the [RV1106 TRM](https://rockchip.fr/Rockchip%20RV1106%20TRM%20V0.3%20Part1.pdf)
chapters 10 and 23, [Arm PL330 manual](https://documentation-service.arm.com/static/5e8e23bffd977155116a5342)
and the pinned SDK's rv1106.dtsi, clock driver and U-Boot rv1106.c.
See [scanner measurements](scan.md#asynchronous-spi-preview).

Screen replacement, scan completion, cancellation and exceptions release the
surface. Original animation/widget handles and image cache entries are removed
before freeing the backing storage. `ui.blank()` also replaces the active LVGL
root and updates the framebuffer shadow; the Python renderer uses it during
private-screen cleanup. The raw diagnostic `display.blit_nv12` API remains separate.
A camera stop failure retains its active ownership flag for a later retry.

The public multipart fixture exposed three MicroPython port issues: native
binascii needs an ASCII buffer rather than a string; the source transformer must
preserve local variables that shadow imports; and the original Base43 decoder
needs `reversed(v)` and a list reverse buffer instead of a stepped bytes slice and
bytearray.reverse. The source algorithm and its leading-zero behavior remain
unchanged, checked against the original CPython implementation.

Reproduce host checks with `mise run baremetal:check`, prepare independent pixels
with `mise run baremetal:app:scan:overlay:prepare`, and run the selected DUT1 RAM
image with `mise run baremetal:app:scan:overlay:dut1:gate`. The gate checks RGB
vectors, borrowed-input mutation, original widget states, repeated teardown and
native heap stability. Actual ZXing/original decoder tests cover repeated,
missing and out-of-order fragments, full PSBT byte retrieval and error/interrupt
cleanup. Fixtures are public; they do not qualify optical focus, camera scanning
reliability, wallet signing or hardware security. See the evidence receipt for
individual results. The earlier unexplained reset remains open.
