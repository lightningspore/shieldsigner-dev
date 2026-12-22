import display, machine, time

assert machine.console_status()['usb_only']
display.init('full-pico320')
print(display.status())
for color in (0xF800, 0x07E0, 0x001F, 0xFFFF, 0):
    display.fill(color)
    time.sleep_ms(650)


def rect(x, y, w, h, color):
    pixel = bytes([color >> 8, color & 255])
    for i in range(0, h, 8):
        rows = min(8, h - i)
        display.blit(x, y + i, w, rows, pixel * (w * rows))


for i, col in enumerate((0xF800, 0x07E0, 0x001F, 0xFFE0, 0x07FF, 0xF81F, 0xFFFF, 0x8410)):
    rect(i * 40, 0, 40, 240, col)
for y in (0, 239):
    rect(0, y, 320, 1, 65535)
for x in (0, 319):
    rect(x, 0, 1, 240, 65535)
print('@@FULL_PICO 320x240 bars submitted', display.status())
