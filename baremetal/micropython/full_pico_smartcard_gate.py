# SPDX-License-Identifier: MIT
"""Full Pico only. Insert a reviewed public demo card and keep it seated."""

import display, json, machine, time, ui
from seedsigner_port import boot, smartcard_view
from seedsigner_port.controller import Controller, StopFlowBasedTest
from seedsigner_port.renderer import Renderer

assert machine.console_status()['usb_only'] and display.WIDTH == 320
reader = smartcard_view.reader
assert not reader.blocked


def pulse(key):
    ui.key(key, True)
    ui.key(key, False)


def choose(cfg, target):
    labels = [b if isinstance(b, str) else b['label'] for b in cfg['button_list']]
    assert target in labels
    for _ in range(labels.index(target)):
        pulse(18)
    pulse(10)


class Driver:
    def __init__(self):
        self.steps = ['Card Info', 'Play Movie', 'View Picture', 'Check Again', 'Back']
        self.wallets = None
        self.seen = []
        self.checks = self.frames = self.rows = self.homes = 0
        self.started = time.ticks_ms()
        self.exit = False

    def __getattr__(self, name):
        return getattr(ui, name)

    def tick(self):
        assert ((time.ticks_ms() - self.started) & 0xFFFFFFFF) < 60000
        return ui.tick()

    def mask(self):
        # Feed the actual debouncer. A new screen drops the held key.
        return 16 if self.exit else 0

    def movie_frame(self, data, frame):
        assert not reader.blocked and len(data) == 24000 and frame == self.frames
        display.movie_frame(data, frame)
        self.frames += 1
        if self.frames == 144:
            self.exit = True

    def blit(self, x, y, width, height, pixels):
        assert not reader.blocked and (x, y, width, height) == (0, self.rows * 2, 320, 2)
        display.blit(x, y, width, height, pixels)
        self.rows += 1
        if self.rows == 120:
            self.exit = True

    def render(self, builder, encoded):
        cfg = json.loads(encoded)
        title = cfg.get('top_nav', {}).get('title')
        ui.render(builder, encoded)
        self.exit = False
        if builder in ('opening_splash_screen', 'loading_spinner_screen'):
            return
        print('@@TEST screen', builder, title, time.ticks_ms() - self.started)
        if title == 'Unhardened Build':
            for _ in range(8):
                pulse(18)
            pulse(10)
        elif builder == 'main_menu_screen':
            self.homes += 1
            if self.homes == 2:
                raise StopFlowBasedTest()
            pulse(18)
            pulse(10)
        elif title == 'Tools':
            assert Controller.get_instance().card_reader is reader
            if self.steps:
                choose(cfg, 'Smartcard Tools')
            else:
                pulse(20)
                pulse(10)
        elif title == 'Java Card':
            assert not reader.blocked
            names = [b['label'] for b in cfg['button_list']]
            wallets = [name for name in ('SeedKeeper', 'Satochip') if name in names]
            if self.wallets is None:
                self.wallets = wallets
                self.steps = wallets + self.steps
            assert wallets == self.wallets
            action = self.steps.pop(0)
            if action == 'Back':
                pulse(20)
                pulse(10)
            else:
                choose(cfg, action)
        elif self.wallets and title in self.wallets:
            assert not reader.blocked and 'Read only. Slot off.' in cfg['text']
            assert 'Protocol ' in cfg['text'] and 'Applet ' in cfg['text']
            self.seen.append(title)
            print('@@TEST wallet', title, cfg['text'].replace('\n', ' '))
            pulse(10)
        elif title == 'Card Info':
            assert not reader.blocked and 'Slot off.' in cfg['text']
            assert '%d of 4' % (2 + len(self.wallets)) in cfg['text']
            self.checks += 1
            pulse(10)
        else:
            raise AssertionError('Unexpected smartcard screen')


Controller._instance = Renderer._instance = None
driver = Driver()
renderer = Renderer.configure_instance(backend=driver)
saved_read = renderer.buttons._read
try:
    renderer.buttons._read = driver.mask
    smartcard_view.display = driver
    boot.run()
finally:
    renderer.buttons._read = saved_read
    renderer.buttons.reset_input()
    smartcard_view.display = display
    Renderer._instance = Controller._instance = None
assert not reader.blocked and reader._exchange(0x65)[0] in (1, 2)
assert not driver.steps and driver.homes == 2 and driver.checks == 1
assert driver.seen == driver.wallets
assert driver.frames == 144 and driver.rows == 120
print('@@PASS smartcard-tools', driver.frames, driver.rows, 'slot off')
