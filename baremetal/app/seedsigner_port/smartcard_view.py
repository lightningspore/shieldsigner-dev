# SPDX-License-Identifier: MIT
"""Full Pico Tools entry. No wallet secrets or raw card responses reach the UI."""

import display
import machine
import time
from seedsigner_port import app_screens as screens
from seedsigner_port.gui_constants import (
    FontAwesomeIconConstants as FA,
    SeedSignerIconConstants as Icon,
)
from seedsigner_port.navigation import Destination
from seedsigner_port.smartcard import CardError, CINEMA, GALLERY, PowerUnknown, Reader
from seedsigner_port.view_core import BackStackView, View


def _picture(data):
    # SSP1 has a 16-entry palette and two pixels per byte. Double both axes.
    colors = [bytes(data[i : i + 2]) * 2 for i in range(48, 80, 2)]
    pairs = [left + right for left in colors for right in colors]
    for y in range(120):
        start = 80 + 80 * y
        row = b''.join([pairs[x] for x in data[start : start + 80]])
        display.blit(0, 2 * y, 320, 2, row * 2)


class CardView(View):
    def _notice(self, title, text, warning=False, button='OK'):
        self.run_screen(
            screens.WarningScreen if warning else screens.LargeIconStatusScreen,
            title=title,
            status_headline=None,
            status_icon_size=0,
            text=text,
            show_back_button=False,
            button_data=[screens.ButtonOption(button)],
        )

    def _busy(self, message):
        self.renderer.session.show('loading_spinner_screen', {'text': message})

    def _progress(self, done, count):
        self.renderer.service()
        if self.renderer.buttons.poll() == 'KEY_LEFT':
            raise CardError('Read cancelled.')
        # Rebuilding the LCD after every block would dominate a picture read.
        percent = (done * 10 // count) * 10
        if percent != self.percent:
            self.percent = percent
            self._busy('Keep card in place\n%s %d%%' % (self.media_label, percent))
        elif done % 5 == 0:
            self.renderer.backend.tick()

    def _show(self, kind, data):
        # Playback never holds power on SC1. Use the normal input debounce
        # and keep the controller's idle wipe active outside LVGL.
        self.renderer.display_blank_screen()
        self.renderer.buttons.reset_input()
        movie = kind == CINEMA
        frame = 0
        paused = False
        try:
            if not movie:
                _picture(data)
            while True:
                start = time.ticks_ms()
                if movie and not paused:
                    display.movie_frame(data, frame)
                    frame = (frame + 1) % 144
                while ((time.ticks_ms() - start) & 0xFFFFFFFF) < 83:
                    self.renderer.service()
                    key = self.renderer.buttons.poll()
                    if key in ('KEY_PRESS', 'KEY_LEFT'):
                        return
                    if movie and key == 'KEY1':
                        paused = not paused
                        self.renderer.buttons.reset_input()
                    time.sleep_ms(5)
        finally:
            self.renderer.display_blank_screen()

    def _menu(self, info):
        if 'wallet' in info:
            version = info['version']
            msg = 'Applet v' + version if version else 'Version unavailable'
            self._notice(info['wallet'], msg + '\nRead only. Slot off.')
            return False
        if not info['movie'] and not info['picture']:
            self._notice('Java Card', 'Card responded. No supported applet found.', True)
            return False
        options = []
        if info['movie']:
            options.append(('Play Movie', Icon.CHEVRON_RIGHT, CINEMA))
        if info['picture']:
            options.append(('View Picture', FA.CAMERA, GALLERY))
        options.extend((('Card Info', Icon.INFO, None), ('Check Again', Icon.RESTART, None)))
        while True:
            choice = self.run_screen(
                screens.ButtonListScreen,
                title='Java Card',
                is_button_text_centered=False,
                button_data=[screens.ButtonOption(label, icon) for label, icon, _ in options],
            )
            if choice == screens.RET_CODE__BACK_BUTTON:
                return False
            if choice == len(options) - 1:
                return True
            kind = options[choice][2]
            if kind is None:
                self._notice(
                    'Card Info', 'JCOP3   T=1   3 V\nNo SeedKeeper or Satochip found.\nSlot off.'
                )
                continue
            self.percent = 0
            self.media_label = 'Movie' if kind == CINEMA else 'Picture'
            self._busy('Keep card in place\n%s 0%%' % self.media_label)
            _, data = reader.read_media(kind, self._progress)
            try:
                self._show(kind, data)
            finally:
                del data

    def run(self):
        try:
            while True:
                self._busy('Checking card\nKeep it in place')
                if not self._menu(reader.identify()):
                    break
        except PowerUnknown:
            # With forced presence, never use Retry to start another read.
            while reader.blocked:
                self._notice(
                    'Power unknown',
                    'Keep card in place. Retry or unplug USB.',
                    True,
                    'Retry Power Off',
                )
                self._busy('Turning slot off')
                reader.power_down()
            self._notice('Slot off', 'You can remove the card.')
        except CardError as error:
            self._notice('Smartcard', str(error), True)
        return Destination(BackStackView)


class PicoReader(Reader):
    CardView = CardView

    @staticmethod
    def present():
        # This menu advertises the reader, not a card-presence signal.
        return True


# Retain the shutdown interlock across menu exits and app restarts.
reader = PicoReader(machine.reader, time.sleep_ms)
