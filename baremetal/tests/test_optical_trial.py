# SPDX-License-Identifier: MIT
"""Exercise public ScanView result validation without USB or the UR encoder."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import optical_trial as trial


class TrialTest(unittest.TestCase):
    def setUp(self):
        self.digest = trial.digest(b'public')
        self.info = dict(
            case='ur-psbt',
            qr_type='psbt__ur2',
            view='PSBTSelectSeedView',
            complete=True,
            expired=False,
            ms=1800,
            attempts=37,
            paints=12,
            span_ms=1200,
            hits=28,
            first_hit_ms=300,
            seen=0xFFF,
            symbol_trace='.' * 9 + 'A' * 16 + 'ABCDEFGHIJKL',
            progress=100,
            exposure_lines=408,
            gain_code=167,
            ae_mean_q8=7900,
            psbt_sha256=self.digest,
            inputs=1,
            outputs=2,
        )

    def test_scan_frame_length_requires_delayed_multipart_progress(self):
        for total in (None, 1360, 1408):
            info = dict(self.info, frame_lines=total, ms=2500)
            self.assertEqual(
                trial.verify(info, 'ur-psbt', 24, 6500, self.digest)['frame_lines'], total
            )
        for total in (True, 1360.0, 1359, 1408):
            with self.assertRaises(ValueError):
                trial.verify(dict(self.info, frame_lines=total), 'ur-psbt', 24, 6500, self.digest)

    def test_uses_request_gain_and_requires_an_earlier_hit(self):
        info = dict(
            timing_enabled=True,
            timing_frame=2,
            timing_ms=2000,
            timing_gain=3072,
            frame_lines=1408,
            attempts=4,
            ms=2400,
            symbol_trace='.A.B',
            gain_code=128,
        )
        for gain, lines in [(3071, 1360), (3072, 1408), (6143, 1408), (6144, 1360)]:
            report = trial.verify_timing(dict(info, timing_gain=gain, frame_lines=lines), True)
            self.assertEqual(report['timing_gain'], gain)
        for changes in (
            dict(timing_ms=1999),
            dict(timing_ms=2401),
            dict(timing_frame=1),
            dict(timing_frame=4),
            dict(timing_gain=0),
            dict(timing_gain=True),
            dict(frame_lines=1360),
            dict(timing_enabled=False),
        ):
            with self.assertRaises(ValueError):
                trial.verify_timing(dict(info, **changes), True)

    def test_probe(self):
        text = trial.script('address', [self.digest], 1500)
        compile(text, 'probe', 'exec')
        self.assertIn('SCAN_CHECK=(1500, ', text)
        self.assertIn(self.digest, text)
        for case, hashes, budget in (
            ('unknown', [self.digest], 500),
            ('ur-psbt', [], 500),
            ('ur-psbt', ['bad'], 500),
            ('ur-psbt', [self.digest] * 2, 500),
            ('seedqr', [self.digest, 'b' * 64], 500),
            ('address', [self.digest], 499),
            ('address', [self.digest], 60001),
        ):
            with self.assertRaises(ValueError):
                trial.script(case, hashes, budget)

    def test_exposure_target_is_explicit_and_bounded(self):
        for value in (0, 8, 24, 200):
            code = trial.script('address', [self.digest], 1500, ae_target=value)
            compile(code, 'probe', 'exec')
            self.assertIn(f'OPTICAL_AE_TARGET={value}\n', code)
        for value in (-1, 1, 7, 201, False, 12.0, '24'):
            with self.assertRaises(ValueError):
                trial.script('address', [self.digest], 1500, ae_target=value)

    def test_completion_requires_clean_usb_and_matching_dma(self):
        serial = (
            "=== print('@@SCAN_RESULT', info)\r\n"
            '@@OPTICAL_RESET_BEFORE None\r\n'
            '@@SCAN_DMA before/after 990 1002\r\n'
            f'@@SCAN_RESULT {self.info!r}\r\n'
            '@@CONSOLE_DONE ' + '0' * 24 + '\r\n'
        )
        self.assertEqual(trial.read_result(serial), self.info)
        for bad in (
            serial.replace('1002', '1001'),
            serial.replace('None', 'watchdog'),
            serial.replace('@@CONSOLE_DONE', 'echo'),
            serial + serial,
            serial + 'Traceback (most recent call last)',
        ):
            with self.assertRaises(ValueError):
                trial.read_result(bad)

    def check(self, **changes):
        return trial.verify(dict(self.info, **changes), 'ur-psbt', 24, 1600, self.digest)

    def test_verified(self):
        result = self.check()
        self.assertEqual(result['outcome'], 'verified')
        self.assertEqual(result['attempts_s'], 30)
        self.assertEqual(result['distinct'], 12)
        self.assertNotIn(self.digest, str(result))
        for bad in (
            dict(attempts=27),
            dict(span_ms=0),
            dict(expired=True),
            dict(ms=200),
            dict(hits=11),
            dict(hits=True),
            dict(seen=1 << 24),
            dict(paints=38),
            dict(view='WrongView'),
            dict(inputs=2),
            dict(gain_code=0),
            dict(exposure_lines=1353),
            dict(ae_mean_q8=None),
            dict(psbt_sha256=self.digest[:16]),
        ):
            with self.assertRaises(ValueError):
                self.check(**bad)

    def test_static(self):
        for case in ['address', 'seedqr']:
            view, qr_type, key = trial.CASES[case]
            info = dict(
                self.info,
                case=case,
                view=view,
                qr_type=qr_type,
                attempts=1,
                hits=1,
                seen=1,
                symbol_trace='A',
                span_ms=0,
                paints=0,
                words=12,
            )
            info[key] = self.digest
            result = trial.verify(info, case, 1, 1600, self.digest)
            self.assertIsNone(result['attempts_s'])
            with self.assertRaises(ValueError):
                trial.verify(info, case, 1, 1600, self.digest[:-1] + 'x')

    def test_expiry_is_a_result_only_after_cleanup(self):
        self.info.update(expired=True, complete=False, view=None, progress=40)
        self.info.pop('psbt_sha256')
        self.assertEqual(self.check()['outcome'], 'partial')
        self.info.update(
            hits=0, first_hit_ms=0, seen=0, progress=0, qr_type='None', symbol_trace='.' * 37
        )
        self.assertEqual(self.check()['outcome'], 'no_matches')
        for changes in (dict(progress=40), dict(view='A'), dict(ms=1550)):
            with self.assertRaises(ValueError):
                self.check(**changes)

    def test_order_duplicates_and_gaps_survive_public_trace(self):
        self.assertEqual(trial.trace_indexes('A.BBA.Zaf', 32), [1, 0, 2, 2, 1, 0, 26, 27, 32])
        self.assertEqual(self.check()['symbol_trace'], self.info['symbol_trace'])
        trace = self.info['symbol_trace']
        for invalid in (
            None,
            '',
            'A' * 4097,
            'A' * 37,
            trace[1:],
            trace[:-1] + '.',
            trace[:-1] + 'M',
            trace[1:] + '.',
            'X' + trace[1:],
            trace[:-1] + 'Y',
        ):
            with self.assertRaises(ValueError):
                self.check(symbol_trace=invalid)
