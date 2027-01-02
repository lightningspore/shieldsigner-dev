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
# Only the regression suite enables the public deck check and scan budget.
# Observe extraction before DecodeQR suppresses consecutive duplicate parts.
check = globals().pop('SCAN_CHECK', None)
hits = first_hit = seen = 0
expired = False


class ScanBudgetExpired(Exception):
    pass


if check:
    import camera
    from seedsigner_port.decode_qr import DecodeQR

    extract = DecodeQR.extract_qr_data
    budget_ms, expected = check
    assert 500 <= budget_ms <= 60000 and 1 <= len(expected) <= 32
    # One byte per attempted frame. Only the bounded public-fixture gate
    # records positions. Never retain the scanned image or its payload.
    symbols = b'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdef'
    trace = bytearray()

    def checked_extract(image, is_binary=False):
        global hits, first_hit, seen
        data = extract(image, is_binary)
        if data is not None:
            digest = hashlib.sha256(data).hexdigest()
            if digest not in expected:
                raise AssertionError('Unexpected optical symbol')
            if not hits:
                first_hit = (time.ticks_ms() - t) & 0xFFFFFFFF
            hits += 1
            index = expected.index(digest)
            seen |= 1 << index
            trace[-1] = symbols[index]
        return data


def timed_add(image):
    global frames, first, last, paints, final_meter
    last = time.ticks_ms()
    if not frames:
        first = last
    frames += 1
    if check:
        # More than twice the 30 Hz preview limit for the longest budget.
        assert frames <= 4096
        trace.append(46)  # '.' unless checked_extract found a deck member
    result = original_add(image)
    complete = view.decoder.is_complete
    if complete or (check and ((time.ticks_ms() - t) & 0xFFFFFFFF) >= budget_ms):
        paints = ui.scan_state()['frames']
        if check:
            # The timing and exposure snapshot disappears during preview teardown.
            final_meter = camera.meter()
            assert final_meter['frame'] == frames
            if target_override is not None:
                assert camera.settings()['ae_target'] == target_override
        if not complete:
            # Stop at a frame boundary so the normal camera and LCD cleanup runs.
            raise ScanBudgetExpired()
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

target_override = globals().pop('OPTICAL_AE_TARGET', None)
if target_override is not None:
    assert check
    saved_target = camera.settings()['ae_target']
timing = globals().pop('OPTICAL_TIMING', None)
if timing is not None:
    assert check and CASE == 'ur-psbt'
    saved_timing = c.camera.adjust_scan_timing
    assert saved_timing is not None
    timing_frame = timing_ms = timing_gain = 0

    def observe_timing():
        global timing_frame, timing_ms, timing_gain
        assert timing_frame == 0
        timing_frame = frames
        timing_ms = (time.ticks_ms() - t) & 0xFFFFFFFF
        timing_gain = camera.meter()['gain_code']
        return saved_timing()


shutter = globals().pop('OPTICAL_SHUTTER', None)
if shutter is not None:
    assert check and CASE == 'ur-psbt' and timing is None and target_override is None
    lines, gain = shutter
    saved_backend = c.camera.backend

    # Use the same pass-through for the auto and manual arms. Only the
    # preview startup arguments differ. Leave native scan timing connected.
    class MeasurementCamera:
        def init(self):
            camera.init()

        def start_preview(self):
            if lines:
                camera.start_preview(exposure_lines=lines, gain_code=gain)
            else:
                camera.start_preview()

        def next_preview(self):
            return camera.next_preview()

        def stop_preview(self):
            camera.stop_preview()


t = time.ticks_ms()
try:
    if shutter is not None:
        c.camera.backend = MeasurementCamera()
    if timing is not None:
        c.camera.adjust_scan_timing = observe_timing if timing else None
    if target_override is not None:
        camera.settings(ae_target=target_override)
        assert camera.settings()['ae_target'] == target_override
    if check:
        DecodeQR.extract_qr_data = staticmethod(checked_extract)
    d = view.run()
except ScanBudgetExpired:
    expired = True
finally:
    if timing is not None:
        c.camera.adjust_scan_timing = saved_timing
    if check:
        DecodeQR.extract_qr_data = staticmethod(extract)
    if sync:
        ScanPreview.begin = original_begin
    if shutter is not None:
        c.camera.backend = saved_backend
    view.decoder.add_image = original_add
    try:
        c.camera.stop_video_stream_mode()
    finally:
        if target_override is not None:
            camera.settings(ae_target=saved_target)
            assert camera.settings()['ae_target'] == saved_target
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
    'view': None if expired else d.View_cls.__name__,
    'complete': dec.is_complete,
    'qr_type': str(dec.qr_type),
}
if check:
    if shutter is not None:
        assert final_meter['manual'] == bool(lines)
        if lines:
            assert final_meter['frame_lines'] == 1360
            assert (final_meter['exposure_lines'], final_meter['gain_code']) == shutter
        info['manual'] = final_meter['manual']
    if target_override is not None:
        info['ae_target'] = target_override
    if timing is not None:
        info['timing_enabled'] = timing
        info.update(timing_frame=timing_frame, timing_ms=timing_ms, timing_gain=timing_gain)
    info.update(
        expired=expired,
        attempts=frames,
        paints=paints,
        span_ms=span,
        hits=hits,
        first_hit_ms=first_hit,
        seen=seen,
        symbol_trace=bytes(trace).decode(),
        progress=100 if dec.is_complete else dec.get_percent_complete(),
        exposure_lines=final_meter['exposure_lines'],
        gain_code=final_meter['gain_code'],
        ae_mean_q8=final_meter['ae_mean_q8'],
        frame_lines=final_meter.get('frame_lines'),
    )
if not expired and dec.is_psbt:
    p = dec.get_psbt()
    digest = hashlib.sha256(p.serialize()).hexdigest()
    info['psbt_sha256'] = digest if check else digest[:16]
    info['inputs'] = len(p.inputs)
    info['outputs'] = len(p.outputs)
if not expired and dec.is_address:
    if check:
        info['address_sha256'] = hashlib.sha256(dec.get_address().encode()).hexdigest()
    else:
        info['address'] = dec.get_address()
if not expired and dec.is_seed:
    words = dec.get_seed_phrase()
    info['words'] = len(words)
    if check:
        info['seed_sha256'] = hashlib.sha256(' '.join(words).encode()).hexdigest()
    else:
        info['first_last'] = (words[0], words[-1])  # PUBLIC test seed only
print('@@SCAN_RESULT', info)
gc.collect()
