# SPDX-License-Identifier: MIT
# Live switch test via the app's debouncer. No simulated input.
import display, machine, time, ui
from seedsigner_port.buttons import NAMES
from seedsigner_port.hardware_buttons import HardwareButtons
from seedsigner_port.native_ui import ScreenSession

ui.init()
assert machine.console_status()['usb_only']
assert display.status()['gpio_ddr_low'] == 0
assert display.status()['gpio_ddr_high'] == 24
buttons = HardwareButtons.get_instance()
buttons.reset_input()
screen = ScreenSession()
seen = []
start = time.ticks_ms()
while len(seen) < len(NAMES):
    remaining = [key for key in NAMES if key not in seen]
    screen.show_screen(
        'ButtonListScreen',
        {'title': 'Press keys %d/8' % len(seen), 'button_data': remaining},
    )
    while True:
        if ((time.ticks_ms() - start) & 0xFFFFFFFF) > 180000:
            print('@@MISSING', remaining)
            raise RuntimeError('button timeout')
        key = buttons.poll()
        if key in remaining:
            seen.append(key)
            print('@@KEY', key)
            break
        time.sleep_ms(5)
screen.show_screen(
    'MainMenuScreen', {'title': '8/8 OK', 'button_data': ['Scan', 'Seeds', 'Tools', 'Settings']}
)
print('@@PASS all-eight-physical-inputs', seen)
