"""Validate measurement encoding without optional QR dependencies or a board."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from camera_light import probe, summarize


class LightTest(unittest.TestCase):
    def test_script(self):
        script = probe(['public symbol'], 36, 122, 0)
        self.assertNotIn('public symbol', script)
        compile(script, 'probe', 'exec')
        self.assertIn("PREVIEW={}", script)
        focus = probe(['public'], 4, 122, 0, focus_meter=True)
        self.assertIn("PREVIEW={'focus_meter': True}", focus)
        self.assertIn('METER=True', focus)
        with self.assertRaises(ValueError):
            probe(['public'], 4, 122, 0, focus_meter=1)
        self.assertIn(
            "'gain_code': 128", probe(['test'], 4, 122, 0, exposure_lines=20, gain_code=128)
        )
        self.assertIn("'bayer_nr_iso': 1600", probe(['test'], 4, 122, 0, bayer_nr_iso=1600))
        for bad in (
            {'bayer_nr_iso': 0},
            {'bayer_nr_iso': 175},
            {'bayer_nr_iso': 102400},
            {'gain_code': 128},
            {'exposure_lines': 0},
            {'exposure_lines': 1, 'gain_code': 127},
            {'exposure_lines': 122, 'flicker_hz': 60},
        ):
            with self.assertRaises(ValueError):
                probe(['test'], 4, 122, 0, **bad)
        self.assertIn("'saturation': 0", probe(['test'], 4, 122, 0, saturation=0))
        self.assertIn('FLICKER_HZ=0', probe(['test'], 4, 122, 0, flicker_hz=0))
        with self.assertRaises(ValueError):
            probe(['test'], 4, 122, 0, flicker_hz=100)
        for bad in ({'weird': 5}, {'hue': -1}, {'contrast': 256}):
            with self.assertRaises(ValueError):
                probe(['test'], 4, 122, 0, **bad)
        for args in ((1, 122, 0), (513, 122, 0), (4, 1353, 0), (4, 122, 1)):
            with self.assertRaises(ValueError):
                probe(['test'], *args)

    def test_report(self):
        lines = ['=== @@LIGHT_START 4 6', '@@LIGHT_START 77000 91000']
        lines.extend(
            f'@@LIGHT_ROW {ms} 10 18 122 128 {hit} 20 90 154'
            for ms, hit in [(120, 0), (220, 1), (255, 2), (295, 2)]
        )
        lines.extend(['@@LIGHT_END 4', '@@CONSOLE_DONE ' + 'a' * 24])
        serial = '\r\n'.join(lines)
        report = summarize(serial)
        self.assertEqual(report['ready_us'], 91000)
        self.assertEqual(report['first_hit_ms'], 220)
        self.assertEqual(report['tail_fps'], 25)
        self.assertEqual(report['tail_matches_per_s'], 25)
        self.assertEqual(report['median_hit_decode_ms'], 18)
        self.assertEqual(report['median_miss_decode_ms'], 18)
        self.assertEqual(report['longest_miss_streak'], 1)
        self.assertEqual(report['hits'], 3)
        self.assertEqual(report['unique_symbols'], 2)
        self.assertEqual(report['meters'], [])
        meter_lines = [f'@@LIGHT_METER {i} 33333 2990 2220 0 6 54 300 128 1 0' for i in range(1, 5)]
        detailed = '\n'.join(lines[:-2] + meter_lines + lines[-2:])
        self.assertEqual(summarize(detailed)['meters'][3][2], 2990)
        focus = [f'@@LIGHT_FOCUS {i} 390 439 1 2 3 4' for i in range(1, 5)]
        chart = '\n'.join(lines[:-2] + meter_lines + focus + lines[-2:])
        self.assertEqual(summarize(chart)['focus'][-1], [4, 390, 439, 1, 2, 3, 4])
        for invalid in (
            '',
            focus[1],
            focus[0] + ' 0',
            focus[0].replace('390', '4096'),
            focus[0][:-1] + '-1',
            focus[0][:-1] + str(225 << 22),
        ):
            with self.assertRaises(ValueError):
                summarize(chart.replace(focus[0], invalid))
        self.assertIsNone(summarize(detailed)['tail_stage_medians'])
        with self.assertRaises(ValueError):
            summarize(detailed.replace(meter_lines[2], ''))
        with self.assertRaises(ValueError):
            summarize(detailed.replace(meter_lines[3], meter_lines[0]))
        timed = [
            line + (' None None 2303' if i == 0 else ' 8160 8953 1745')
            for i, line in enumerate(meter_lines)
        ]
        staged = '\n'.join(lines[:-2] + timed + lines[-2:])
        self.assertEqual(summarize(staged)['meters'][0][-3:], [None, None, 2303])
        self.assertEqual(summarize(staged)['meters'][2][-3:], [8160, 8953, 1745])
        self.assertEqual(
            summarize(staged)['tail_stage_medians'],
            {'raw_wait_us': 8160, 'isp_us': 8953, 'feedback_us': 1745},
        )
        for bad in (
            staged.replace(timed[2], meter_lines[2]),
            staged.replace('None None', '0 0'),
            staged.replace('8160', '-1'),
            staged.replace('8953', 'None'),
            staged.replace('1745', '0'),
        ):
            with self.assertRaises(ValueError):
                summarize(bad)
        readers = [
            '@@LIGHT_READER 1 0 9 2 0 0 4000 7000',
            '@@LIGHT_READER 2 3 5 3 2 0 3200 4100',
            '@@LIGHT_READER 3 4 9 2 2 1 4000 5120',
            '@@LIGHT_READER 4 2 2 1 2 1 3000 4150',
        ]
        log = '\n'.join(readers + [staged])
        report = summarize(log)
        self.assertIsNone(report['blue_attempts'])
        blue = summarize('@@LIGHT_BLUE 1 1\n' + log)
        self.assertEqual((blue['blue_attempts'], blue['blue_hits']), (1, 1))
        for counts in ('2 0', '0 1', '1 -1', '1', '0 0\n@@LIGHT_BLUE 0 0'):
            with self.assertRaises(ValueError):
                summarize('@@LIGHT_BLUE ' + counts + '\n' + log)
        self.assertEqual(
            report['reader_paths'], dict(miss=1, reduced=0, tracked=1, local=1, native=1)
        )
        self.assertEqual(report['median_reader_us'], 3600)
        self.assertIsNone(report['rejected_micro_candidates'])
        wide = log.replace('1 0 9 2', '1 0 13 6')
        self.assertEqual(summarize('@@LIGHT_REJECTED 2\n' + wide)['rejected_micro_candidates'], 2)
        self.assertEqual(report['median_overhead_us'], 1135)
        for bad in (
            log.replace(readers[0], ''),
            log.replace('4000 7000', '4000 2300'),
            log.replace('3 4 9 2', '3 4 1 2'),
            log.replace('3 4 9 2', '2 4 9 2'),
            log.replace('1 0 9 2', '1 1 9 2'),
            log.replace('2 3 5 3', '2 3 5 1'),
            log.replace('2 3 5 3', '2 3 5 5'),
            '@@LIGHT_REJECTED 7\n' + log,
            '@@LIGHT_REJECTED 1\n@@LIGHT_REJECTED 2\n' + log,
        ):
            with self.assertRaises(ValueError):
                summarize(bad)
        blank = serial.replace('128 1', '128 0').replace('128 2', '128 0')
        self.assertIsNone(summarize(blank)['first_hit_ms'])
        self.assertIsNone(summarize(blank)['median_hit_decode_ms'])
        self.assertEqual(summarize(blank)['tail_matches_per_s'], 0)
        self.assertEqual(summarize(blank)['longest_miss_streak'], 4)
        for bad in (
            serial + '\n' + serial,
            serial[:-1],
            serial.replace('295', '99'),
            serial.replace('END 4', 'END 3'),
            serial.replace('128 1', '128 33'),
        ):
            with self.assertRaises(ValueError):
                summarize(bad)

    def test_tail_intervals_and_miss_runs(self):
        lines = ['@@LIGHT_START 100 200']
        for i, hit in enumerate([1, 0, 0, 0, 1, 1, 0, 1], 1):
            lines.append(f'@@LIGHT_ROW {i * 100} 10 {i * 2} 122 128 {hit} 20 90 154')
        lines.extend(['@@LIGHT_END 8', '@@CONSOLE_DONE ' + 'a' * 24])
        report = summarize('\n'.join(lines))
        self.assertEqual(report['longest_miss_streak'], 3)
        self.assertEqual(report['tail_fps'], 10)
        self.assertEqual(report['tail_matches_per_s'], 6.67)
        self.assertEqual(report['unique_symbols'], 1)
        self.assertEqual(report['median_hit_decode_ms'], 11)
        self.assertEqual(report['median_miss_decode_ms'], 7)
