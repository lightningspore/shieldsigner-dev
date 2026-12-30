# SPDX-License-Identifier: MIT
# Deterministic CDC payload. The host must compare every row before declaring success.
import machine
import time

print('@@USB_BEFORE', machine.console_status())
for i in range(512):
    size = (63, 64, 65, 511, 512, 513, 640, 1024)[i % 8]
    print('%04d:' % i + chr(65 + i % 26) * size)
    time.sleep_ms(3)
print('@@USB_AFTER', machine.console_status())
