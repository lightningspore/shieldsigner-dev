# SPDX-License-Identifier: MIT
# Optical end-to-end scan: original ScanView + native scan screen + real camera.
# The host (tools/optical_scan_test.py) shows a PUBLIC QR on a monitor and
# prepends CASE='<name>'. Prints the original routing result; host asserts it.
import ui, gc, time, hashlib, machine
from seedsigner_port.renderer import Renderer
from seedsigner_port.controller import Controller
from seedsigner_port.view_scan import ScanView

print('@@OPTICAL_RESET_BEFORE', machine.last_reset())
machine.clear_reset_record()
ui.init()
Renderer._instance = None
Renderer.configure_instance()
Controller._instance = None
c = Controller.get_instance()
view = ScanView()
# Count actual application attempts, including duplicate reads and misses.
# Measure first-to-last intervals separately from startup and routing.
frames = first = last = paints = 0
original_add = view.decoder.add_image


def timed_add(image):
    global frames, first, last, paints
    last = time.ticks_ms()
    if not frames:
        first = last
    frames += 1
    result = original_add(image)
    if view.decoder.is_complete:
        paints = ui.scan_state()['frames']
    return result


view.decoder.add_image = timed_add
dma = ui.scan_dma() if hasattr(ui, 'scan_dma') else None
# Optional paired benchmark. Hide only the asynchronous entry point on
# this preview instance to exercise the production synchronous fallback.
sync = globals().pop('FORCE_SYNC', False)
if sync:
    from seedsigner_port.scan_screen import ScanPreview

    class SyncBackend:
        def __getattr__(self, name):
            if name == 'scan_present':
                raise AttributeError(name)
            return getattr(ui, name)

    original_begin = ScanPreview.begin

    def sync_begin(self):
        self.backend = SyncBackend()
        original_begin(self)

    ScanPreview.begin = sync_begin

t = time.ticks_ms()
try:
    d = view.run()
finally:
    if sync:
        ScanPreview.begin = original_begin
    view.decoder.add_image = original_add
    c.camera.stop_video_stream_mode()
ms = (time.ticks_ms() - t) & 0xFFFFFFFF
if dma is not None:
    final = ui.scan_dma()
    print('@@SCAN_DMA before/after', dma['completed'], final['completed'])
    assert not final['error'] and not final['busy'] and not final['restore_pending']
    assert final['submitted'] == final['completed']
    assert final['completed'] - dma['completed'] == (0 if sync else paints)
span = (last - first) & 0xFFFFFFFF
if frames > 1 and span:
    print('@@SCAN_RATE frames/paints/span_ms/fps', frames, paints, span, 1000 * (frames - 1) / span)
dec = view.decoder
info = {
    'case': CASE,
    'ms': ms,
    'view': d.View_cls.__name__,
    'complete': dec.is_complete,
    'qr_type': str(dec.qr_type),
}
if dec.is_psbt:
    p = dec.get_psbt()
    info['psbt_sha256'] = hashlib.sha256(p.serialize()).hexdigest()[:16]
    info['inputs'] = len(p.inputs)
    info['outputs'] = len(p.outputs)
if dec.is_address:
    info['address'] = dec.get_address()
if dec.is_seed:
    words = dec.get_seed_phrase()
    info['words'] = len(words)
    info['first_last'] = (words[0], words[-1])  # PUBLIC test seed only
print('@@SCAN_RESULT', info)
gc.collect()
