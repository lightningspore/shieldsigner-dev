# SPDX-License-Identifier: MIT
# Appended by parity.py after the public plan, QR grids and sample_frame.
import gc, hashlib, ui, time
from seedsigner_port import boot
from seedsigner_port.controller import Controller, StopFlowBasedTest
from seedsigner_port.renderer import Renderer
from seedsigner_port.settings_store import Settings


class ReplayCamera:
    def start_video_stream_mode(self):
        pass

    def stop_video_stream_mode(self):
        pass

    def read_video_stream(self):
        gc.collect()
        assert grids
        return sample_frame(grids.pop(0))


def replay_wait(timeout_ms=None):
    name, screen, keys = plan.pop(0)
    print('@@SCREEN', name, session.current)
    assert session.current == screen + '_screen'
    # Sample the pulsing yellow edge in its full-brightness hold.
    if name == "warning":
        start = time.ticks_ms()
        while ui.framebuffer()[0] != 0xFE:
            assert ((time.ticks_ms() - start) & 0xFFFFFFFF) < 3000
            time.sleep_ms(12)
            ui.tick()
    print('@@FRAME', name, hashlib.sha256(ui.framebuffer()).hexdigest())
    if not keys:
        raise StopFlowBasedTest()
    for key in keys:
        code = {'d': 18, 'e': 10, 'r': 19, 'l': 20}[key]
        ui.key(code, True)
        ui.key(code, False)
        event = ui.event()
        assert (event is not None) == (key == 'e')
    return event


Controller._instance = Renderer._instance = Settings._instance = None
try:
    session = Renderer.get_instance().session
    session.wait = replay_wait
    Controller.get_instance()._camera = ReplayCamera()
    boot.run()
    assert not plan and not grids and not ui.scan_state()['active']
finally:
    Controller._instance = Renderer._instance = Settings._instance = None
    del session
    gc.collect()
    Renderer.get_instance().session.show_screen(
        'MainMenuScreen', {'title': 'Home', 'button_data': ['Scan', 'Seeds', 'Tools', 'Settings']}
    )
print('@@PARITY_END')
