# SPDX-License-Identifier: MIT
"""Interactive public screen fixtures using the firmware LVGL bridge."""

import argparse
import ctypes as C
import hashlib
import json
from pathlib import Path
import time

OUT = Path(__file__).resolve().parents[1] / 'build/desktop'
HOME = ['Scan', 'Seeds', 'Tools', 'Settings']
MENUS = {
    'Scan': ['SeedQR', 'Animated PSBT', 'Address'],
    'Seeds': ['Scan a SeedQR', 'Enter 12 words', 'Enter 24 words'],
    'Tools': ['Address Explorer', 'Verify Address', 'Final Word', 'Text QR'],
    'Settings': ['Language', 'Network', 'QR Density', 'Advanced', 'About'],
}


def screen(page):
    if page == 'Home':
        return 'main_menu_screen', dict(top_nav={'title': page}, button_list=HOME)
    return 'button_list_screen', dict(
        top_nav={'title': page}, button_list=MENUS[page], is_button_text_centered=False
    )


class Native:
    def __init__(self):
        self.lib = C.CDLL(str(OUT / 'libsignerui.so'))
        self.lib.sim_frame.restype = C.c_void_p
        self.lib.bm_nativeui_error.restype = C.c_char_p
        self.call('init', 320)

    def call(self, method, *args):
        if getattr(self.lib, 'bm_nativeui_' + method)(*args) < 0:
            raise RuntimeError(self.lib.bm_nativeui_error().decode())

    def render(self, page):
        builder, config = screen(page)
        self.call('render', builder.encode(), json.dumps(config).encode())

    def key(self, code):
        self.call('key', code, 1)
        self.call('key', code, 0)
        stat = self.lib.bm_nativeui_stat
        if stat(2):
            event = stat(2), stat(3)
            self.lib.bm_nativeui_consume_event()
            return event

    def frame(self):
        return C.string_at(self.lib.sim_frame(), 320 * 240 * 2)


def image(raw):
    from PIL import Image

    # LCD byte order is big endian, Pillow BGR;16 takes little endian.
    data = bytearray(raw)
    data[::2], data[1::2] = raw[1::2], raw[::2]
    return Image.frombytes('RGB', (320, 240), bytes(data), 'raw', 'BGR;16')


def scenarios():
    for index, keys in enumerate([[], [19], [18], [19, 18]]):
        yield 'home-' + HOME[index].lower(), 'Home', keys, index
    for page in HOME:
        yield page.lower(), page, [18], 1


def exercise(ui):
    hashes = {}
    for name, page, keys, index in scenarios():
        ui.render(page)
        for code in keys:
            if ui.key(code) is not None:
                raise RuntimeError(name + ' selected too soon')
        raw = ui.frame()
        image(raw).save(OUT / (name + '.png'))
        hashes[name] = hashlib.sha256(raw).hexdigest()
        if ui.key(10) != (1, index):
            raise RuntimeError(name + ' wrong selection')
    if len(set(hashes.values())) != len(hashes):
        raise RuntimeError('Repeated screen')
    return hashes


def interactive(ui):
    import pygame as pg

    pg.init()
    window = pg.display.set_mode((960, 720))
    clock = pg.time.Clock()
    mapping = {
        pg.K_UP: 17,
        pg.K_DOWN: 18,
        pg.K_LEFT: 20,
        pg.K_RIGHT: 19,
        pg.K_RETURN: 10,
        pg.K_SPACE: 10,
        pg.K_1: 49,
        pg.K_2: 50,
        pg.K_3: 51,
    }
    page = 'Home'
    ui.render(page)
    frames = -1
    note = 'Arrows • Enter • Esc home • S screenshot'
    while True:
        for event in pg.event.get():
            if event.type == pg.QUIT:
                return
            if event.type != pg.KEYDOWN:
                continue
            if event.key == pg.K_s:
                path = OUT / ('shot-%d.png' % time.time_ns())
                image(ui.frame()).save(path)
                note = path.name
            elif event.key == pg.K_ESCAPE:
                page = 'Home'
                ui.render(page)
            elif event.key in mapping:
                selected = ui.key(mapping[event.key])
                if selected:
                    kind, index = selected
                    if kind == 1 and 0 <= index < 4 and page == 'Home':
                        page = HOME[index]
                        ui.render(page)
                    elif kind == 1 and page in MENUS and 0 <= index < len(MENUS[page]):
                        note = 'Preview only • ' + MENUS[page][index] + ' • Esc home'
                    else:
                        page = 'Home'
                        ui.render(page)
        ui.call('tick')
        current = ui.lib.bm_nativeui_stat(0)
        if current != frames:
            rgb = pg.image.frombytes(image(ui.frame()).tobytes(), (320, 240), 'RGB')
            pg.transform.scale(rgb, window.get_size(), window)
            pg.display.flip()
            frames = current
        pg.display.set_caption('ShieldSigner  /  UI simulator  /  ' + page + '    ' + note)
        clock.tick(60)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    if parser.parse_args().check:
        print(json.dumps(exercise(Native()), indent=2))
    else:
        interactive(Native())
