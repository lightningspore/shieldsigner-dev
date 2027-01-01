# SPDX-License-Identifier: MIT
"""Session-only card fixtures. The reader supplies only an insertion ID and card type."""

import card_slot
from seedsigner_port import app_screens as screens
from seedsigner_port.controller import Controller
from seedsigner_port.navigation import Destination
from seedsigner_port.view_core import View, BackStackView

# Only store the word count of either public zero-entropy fixture.
keeper = [12]
chip = 24


def words(length):
    return ['abandon'] * (length - 1) + ['about' if length == 12 else 'art']


class Removed(Exception):
    pass


class CardView(View):
    def check_slot(self):
        if card_slot.state() != self.token:
            raise Removed()

    def menu(self, title, labels):
        # Poll the reader between native key events so removing a card cancels
        # a pending selection, even if the same card is immediately reinserted.
        session = self.renderer.session
        session.show_screen(
            'ButtonListScreen',
            {
                'title': title,
                'is_button_text_centered': False,
                'button_data': [screens.ButtonOption(label) for label in labels],
            },
        )
        while True:
            self.check_slot()
            event = session.poll()
            if event is not None:
                return session.screen_result(event)
            session.sleep(5)

    def notice(self, title, text, warning=False):
        self.run_screen(
            screens.WarningScreen if warning else screens.LargeIconStatusScreen,
            title=title,
            status_headline=None,
            text=text,
            show_back_button=False,
            button_data=[screens.ButtonOption('OK')],
        )

    def choose_seed(self):
        from seedsigner_port.seed import Seed

        available = []
        for seed in self.controller.storage.seeds:
            if type(seed) is Seed and not seed.has_passphrase:
                for length in (12, 24):
                    if seed.mnemonic_list == words(length) and length not in available:
                        available.append(length)
        if not available:
            self.notice('No matching seeds', 'Scan a 12 or 24 word test SeedQR first.', True)
            return None
        index = self.menu('Select Seed', ['BIP39 · %d words' % n for n in available])
        return available[index] if index < len(available) else None

    def seedkeeper(self):
        from seedsigner_port.seed import Seed
        from seedsigner_port.view_seed import SeedFinalizeView

        while True:
            self.check_slot()
            action = self.menu('SeedKeeper', ['Load Seed', 'Save Seed', 'Delete Secret'])
            if action == screens.RET_CODE__BACK_BUTTON:
                return
            if action == 1:
                length = self.choose_seed()
                if length in keeper:
                    self.notice('SeedKeeper', 'Seed already stored.', True)
                elif length:
                    keeper.append(length)
                    self.notice('SeedKeeper', 'Seed saved.')
                continue
            if not keeper:
                self.notice('SeedKeeper', 'No secrets stored.', True)
                continue
            index = self.menu('Select Secret', ['BIP39 · %d words' % n for n in keeper])
            if index == screens.RET_CODE__BACK_BUTTON:
                continue
            if action == 0:
                self.controller.storage.set_pending_seed(Seed(words(keeper[index])))
                return Destination(SeedFinalizeView)
            if self.menu('Delete Secret?', ['Cancel', 'Delete']) == 1:
                keeper.pop(index)
                self.notice('SeedKeeper', 'Secret deleted.')

    def satochip(self):
        global chip
        from seedsigner_port.seed import Seed
        from seedsigner_port.settings_store import SettingsConstants as C
        from seedsigner_port.encode_qr import GenericStaticQrEncoder
        from seedsigner_port.qr_display import QRDisplayScreen

        while True:
            self.check_slot()
            if not chip:
                if self.menu('Satochip', ['Initialise with Seed']) != 0:
                    return
                chip = self.choose_seed()
                if chip:
                    self.notice('Satochip', 'Seed imported.')
                continue
            action = self.menu(
                'Satochip', ['View Master Fingerprint', 'Export Testnet Xpub', 'Reset Card']
            )
            if action == screens.RET_CODE__BACK_BUTTON:
                return
            if action == 2:
                if self.menu('Reset Satochip?', ['Cancel', 'Reset']) == 1:
                    chip = None
                    self.notice('Satochip', 'Card reset.')
                continue
            seed = Seed(words(chip))
            fingerprint = seed.get_fingerprint(C.TESTNET)
            if action == 0:
                self.notice('Master Fingerprint', fingerprint)
                continue
            path = "m/84'/1'/0'"
            xpub = seed.get_xpub(path, C.TESTNET).to_base58()
            result = self.run_screen(
                screens.SeedExportXpubDetailsScreen,
                fingerprint=fingerprint,
                derivation_path=path,
                xpub=xpub,
            )
            self.check_slot()
            if result != screens.RET_CODE__BACK_BUTTON:
                self.run_screen(QRDisplayScreen, qr_encoder=GenericStaticQrEncoder(data=xpub))

    def run(self):
        self.token = card_slot.state()
        kind = self.token & 3
        try:
            if kind == 1:
                destination = self.seedkeeper()
                if destination:
                    return destination
            elif kind == 2:
                self.satochip()
            elif kind == 3:
                self.notice('Java Card', 'No supported applet found.', True)
            else:
                raise Removed()
        except Removed:
            self.notice('Card removed', 'Reopen Smartcard Tools to try again.', True)
        return Destination(BackStackView)


class Reader:
    CardView = CardView

    @staticmethod
    def present():
        return card_slot.state() & 3


Controller.card_reader = Reader
