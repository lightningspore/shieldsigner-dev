# SPDX-License-Identifier: MIT
# Stand preset 24 words, zero entropy. Never print the camera payload.
import time, ui
from seedsigner_port.renderer import Renderer
from seedsigner_port.controller import Controller
from seedsigner_port.view_scan import ScanView

Renderer._instance = None
Controller._instance = None
controller = Controller.get_instance()
view = ScanView()
started = time.ticks_ms()
try:
    destination = view.run()
    assert destination.View_cls.__name__ == 'SeedFinalizeView'
    assert view.decoder.is_complete and view.decoder.is_seed
    assert list(view.decoder.get_seed_phrase()) == ['abandon'] * 23 + ['art']
    assert not ui.scan_state()['active']
    print('@@PUBLIC_SEEDQR_MS', (time.ticks_ms() - started) & 0xFFFFFFFF)
finally:
    controller.camera.stop_video_stream_mode()
    del view
    Renderer._instance = None
    Controller._instance = None
