# SPDX-License-Identifier: MIT
"""Keep the public movie card seated. Drop replies in RAM, never suppress PowerOff."""

import display, json, machine, ui
from seedsigner_port import smartcard_view
from seedsigner_port.controller import Controller
from seedsigner_port.renderer import Renderer
from seedsigner_port.smartcard import OFF, ON, STATUS
from seedsigner_port.view_core import BackStackView

assert display.WIDTH == 320 and machine.console_status()['usb_only']
reader = smartcard_view.reader
assert not reader.blocked
transfer = reader.transfer


def pulse(key):
    ui.key(key, True)
    ui.key(key, False)


class Fault:
    def __init__(self, lose_status):
        self.lose_status = lose_status
        self.cut = False
        self.shutdown = []
        self.titles = []
        self.starts = 0

    def __getattr__(self, name):
        return getattr(ui, name)

    def exchange(self, op, seq):
        if self.cut:
            assert op in (OFF, STATUS)
            self.shutdown.append(op)
        if op == ON:
            self.starts += 1
        reply = transfer(op, seq)
        if op == 0x43C:
            self.cut = True
            return -4
        if self.cut and len(self.shutdown) <= 6 and (op == OFF or self.lose_status):
            return -4
        return reply

    def render(self, builder, encoded):
        cfg = json.loads(encoded)
        ui.render(builder, encoded)
        if builder == 'loading_spinner_screen':
            return
        title = cfg['top_nav']['title']
        self.titles.append(title)
        if title == 'Java Card':
            assert not reader.blocked
            for _ in range([b['label'] for b in cfg['button_list']].index('Play Movie')):
                pulse(18)
        elif title == 'Power unknown':
            assert reader.blocked and self.shutdown == [OFF, STATUS] * 3
        elif title in ('Slot off', 'Smartcard'):
            assert not reader.blocked
        else:
            raise AssertionError('Unexpected recovery screen')
        pulse(10)


for lose_status in (False, True):
    Controller._instance = Renderer._instance = None
    fault = Fault(lose_status)
    Renderer.configure_instance(backend=fault)
    reader.transfer = fault.exchange
    try:
        dest = smartcard_view.CardView().run()
        assert dest.View_cls is BackStackView
    finally:
        reader.transfer = transfer
        if reader.blocked:
            assert reader.power_down()
        Renderer._instance = Controller._instance = None
    assert fault.cut and fault.starts == 2
    assert fault.shutdown == [OFF, STATUS] * (4 if lose_status else 1)
    assert fault.titles == ['Java Card'] + (
        ['Power unknown', 'Slot off'] if lose_status else ['Smartcard']
    )
    assert reader._exchange(STATUS)[0] in (1, 2)
    print('@@TEST dropped replies', fault.titles, 'slot off')
print('@@PASS smartcard-recovery')
