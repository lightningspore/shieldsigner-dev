# SPDX-License-Identifier: MIT
# Public test patterns only. Export a full-resolution luma frame to the USB REPL.
import camera
import display
import time
import machine

assert machine.console_status()['usb_only']
display.init("full-pico320")
display.fill(0)
camera.init()
frame = camera.capture()
assert len(frame) == 640 * 480 * 3 // 2
display.blit_nv12(frame)
print('@@PICO_CAMERA', camera.timings())
# The full-pico-lcd build omits the native UI's binascii and QR modules.
hex_pairs = ['%02x' % v for v in range(256)]
print('@@PICO_LUMA_BEGIN 640 480')
for y in range(480):
    offset = y * 640
    print('@@PICO_LUMA', y, ''.join(hex_pairs[frame[offset + x]] for x in range(640)))
    time.sleep_ms(4)
print('@@PICO_LUMA_END')
del frame, hex_pairs
