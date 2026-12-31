# SPDX-License-Identifier: MIT
# Exercise the real menu and Version screen using native key pulses on a fresh RAM boot.
import ui, hashlib
from seedsigner_port import view_settings
from seedsigner_port.controller import Controller
from seedsigner_port.renderer import Renderer

Controller._instance = Renderer._instance = None
assert Controller.VERSION == view_settings.APP_VERSION + '+' + view_settings.APP_COMMIT[:8]
print('@@SPLASH_VERSION', Controller.VERSION)
controller = Controller.get_instance()
session = Renderer.get_instance().session
ui.overlays(0, 0)
oldwait = session.wait


def press(timeout_ms=None):
    print('@@FRAME', session.current, hashlib.sha256(ui.framebuffer()).hexdigest())
    ui.key(10, True)
    ui.key(10, False)
    event = oldwait(1500)
    print('@@EVENT', event)
    assert event is not None
    if session.current == 'version_screen':
        assert event == (1, 1000, '')
    return event


session.wait = press
try:
    menu = view_settings.SettingsMenuView
    destination = menu(selected_button_option=menu.VERSION).run()
    assert destination.View_cls is view_settings.VersionView
    destination = destination.View_cls().run()
    assert destination.View_cls is menu
    print('@@VERSION_PASS', view_settings.APP_COMMIT)
finally:
    session.wait = oldwait
    ui.overlays(5)
