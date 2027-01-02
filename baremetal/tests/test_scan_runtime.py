# SPDX-License-Identifier: MIT
"""Original scan-loop integration and preview ownership across error paths."""

from pathlib import Path
import sys, unittest

sys.path.append(str(Path(__file__).resolve().parents[1] / 'app'))
from seedsigner_port.scan_screen import NativeScanScreen, CooperativePreview, NativeVideoStream
from seedsigner_port.decode_qr import DecodeQRStatus as S


class Clock:
    def __init__(self):
        self.now = 0

    def time(self):
        self.now += 0.1
        return self.now


class Buttons:
    def reset_input(self):
        pass

    def check_for_low(self, key):
        return False


class Source:
    def __init__(self, fail=None):
        self.active = False
        self.starts = 0
        self.stops = 0
        self.fail = fail

    def start_video_stream_mode(self):
        if self.fail == 'start':
            raise RuntimeError('start failed')
        self.active = True
        self.starts += 1

    def read_video_stream(self):
        if self.fail == 'read':
            raise RuntimeError('read failed')
        return b'public frame'

    def stop_video_stream_mode(self):
        if self.active:
            self.active = False
            self.stops += 1
        if self.fail == 'stop':
            raise RuntimeError('stop failed')


class Decoder:
    def __init__(self, statuses):
        self.statuses = iter(statuses)

    def add_image(self, image):
        return next(self.statuses)


class ScanRuntimeTest(unittest.TestCase):
    def screen(self, source, statuses, render=None):
        preview = CooperativePreview(render=render if render is not None else lambda frame: None)
        screen = NativeScanScreen(
            decoder=Decoder(statuses),
            camera=source,
            preview=preview,
            buttons=Buttons(),
            clock=Clock(),
        )
        return screen, preview

    def test_original_partial_repeat_complete_lifecycle(self):
        source = Source()
        frames = []
        screen, preview = self.screen(
            source, [S.PART_COMPLETE, S.PART_EXISTING, S.COMPLETE], frames.append
        )
        self.assertIsNone(screen.run())
        self.assertEqual(frames, [b'public frame'] * 3)
        self.assertEqual(
            (source.starts, source.stops, preview.frames, preview.frame_status), (1, 1, 3, 2)
        )
        self.assertFalse(preview.active)
        self.assertFalse(source.active)

    def test_camera_errors_always_close_preview(self):
        for failure in ('start', 'read', 'stop'):
            with self.subTest(failure=failure):
                source = Source(failure)
                screen, preview = self.screen(source, [S.COMPLETE])
                with self.assertRaisesRegex(RuntimeError, failure + ' failed'):
                    screen.run()
                self.assertFalse(preview.active)
                self.assertFalse(source.active)

    def test_render_error_unwinds_camera_and_preview(self):
        def fail(frame):
            raise ValueError('render failed')

        source = Source()
        screen, preview = self.screen(source, [S.COMPLETE], fail)
        with self.assertRaisesRegex(ValueError, 'render failed'):
            screen.run()
        self.assertEqual(source.stops, 1)
        self.assertFalse(preview.active)

    def test_keyboard_interrupt_unwinds_camera_and_preview(self):
        def stop(frame):
            raise KeyboardInterrupt()

        source = Source()
        screen, preview = self.screen(source, [S.COMPLETE], stop)
        screen.decoder._last_psbt_part = b'public fragment'
        with self.assertRaises(KeyboardInterrupt):
            screen.run()
        self.assertIsNone(screen.decoder._last_psbt_part)
        self.assertEqual(source.stops, 1)
        self.assertFalse(preview.active)

    def test_stream_stop_failure_keeps_ownership_for_retry(self):
        class Backend:
            fail = True

            def init(self):
                pass

            def start_preview(self):
                pass

            def stop_preview(self):
                if self.fail:
                    raise RuntimeError('stop not confirmed')

        backend = Backend()
        stream = NativeVideoStream(backend)
        stream.start_video_stream_mode()
        with self.assertRaisesRegex(RuntimeError, 'stop not confirmed'):
            stream.stop_video_stream_mode()
        self.assertTrue(stream.active)
        backend.fail = False
        stream.stop_video_stream_mode()
        self.assertFalse(stream.active)


class ScheduledScanTest(unittest.TestCase):
    def test_only_delayed_partial_scans_request_timing_once_across_clock_wrap(self):
        from unittest.mock import Mock, patch
        from seedsigner_port.scan_screen import ScanPreview

        now = 0xFFFFFF00
        ui = Mock()
        ui.scan_present.return_value = 0
        adjust = Mock()
        with patch.dict(sys.modules, ui=ui):
            preview = ScanPreview(lambda: None, lambda: now, adjust_timing=adjust)
        preview.native = False
        preview.decoder = Mock()
        for round_no in range(2):
            preview.begin()
            for elapsed, progress in [(1999, 20), (2000, 0), (2100, 100), (2200, 25), (2500, 25)]:
                now = (0xFFFFFF00 + elapsed) & 0xFFFFFFFF
                preview.decoder.get_percent_complete.return_value = progress
                preview.show(b'current')
                preview.set_value(1)
                self.assertEqual(adjust.call_count, round_no + int(elapsed >= 2200))
            preview.close()
            self.assertIsNone(preview.scan_start)
            now = 0xFFFFFF00

    def test_busy_preview_drops_old_frame_and_can_fall_back(self):
        from unittest.mock import Mock, patch
        from seedsigner_port.scan_screen import ScanPreview

        ui = Mock()
        ui.scan_present.side_effect = [1, 0, 1, 2]
        service = Mock()
        with patch.dict(sys.modules, ui=ui):
            preview = ScanPreview(service, lambda: 42)
        preview.active = True
        preview.decoder = Mock()
        preview.decoder.get_percent_complete.return_value = 25
        for image in (b'first', b'busy', b'latest'):
            preview.show(image)
            preview.set_value(1)
            self.assertIsNone(preview.pending)
        self.assertEqual(service.call_count, 3)
        self.assertEqual(preview.frames, 2)
        ui.scan_present.assert_called_with(b'latest', 25, 1, True)
        ui.scan_frame.assert_not_called()
        ui.scan_status.assert_not_called()
        preview.show(b'fallback')
        preview.set_value(2)
        ui.scan_frame.assert_called_once_with(b'fallback')
        ui.scan_status.assert_called_once_with(25, 2, True)
        preview.close()
        ui.scan_end.assert_called_once()

    def test_decode_before_paint_and_release(self):
        from unittest.mock import patch
        from seedsigner_port.scan_screen import ScanPreview

        events = []

        class UI:
            def init(self):
                pass

            def scan_frame(self, frame):
                events.append(('paint', frame))

            def scan_status(self, progress, status, active):
                events.append(('status', progress, status, active))

            def scan_end(self):
                events.append('end')

        class Progress:
            percent = 0

            def get_percent_complete(self, weight_mixed_frames=False):
                return self.percent

        now = 0xFFFFFFF0
        with patch.dict(sys.modules, ui=UI()):
            preview = ScanPreview(lambda: events.append('service'), lambda: now)
        preview.active = True
        preview.decoder = Progress()
        preview.show(b'aim')
        self.assertEqual(events, ['service'])
        preview.set_value(3)
        self.assertEqual(events[1], ('paint', b'aim'))
        self.assertIsNone(preview.pending)
        preview.decoder.percent = 10
        now = 32
        preview.show(b'part')
        preview.set_value(1)
        self.assertEqual(events[-1], ('status', 10, 1, True))
        self.assertNotIn(('paint', b'part'), events)
        now = 320
        preview.decoder.percent = 20
        preview.show(b'advance')
        preview.set_value(1)
        self.assertEqual(events[-1], ('status', 20, 1, True))
        now = 400
        preview.show(b'repeat')
        preview.set_value(2)
        self.assertNotIn(('paint', b'repeat'), events)
        now = 920
        preview.show(b'next')
        preview.set_value(2)
        self.assertEqual(events[-1], ('paint', b'next'))
        preview.show(b'complete')
        preview.close()
        self.assertIsNone(preview.pending)
        self.assertEqual(events[-1], 'end')
        self.assertNotIn(('paint', b'complete'), events)
