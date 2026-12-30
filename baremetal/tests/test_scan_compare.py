"""Check pairing and failed-run detection without USB or QR dependencies."""

from contextlib import redirect_stdout
import importlib.util
from io import StringIO
from pathlib import Path
from unittest import TestCase

tools = Path(__file__).resolve().parents[1] / 'tools'
spec = importlib.util.spec_from_file_location('scan_compare', tools / 'scan_compare.py')
compare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(compare)

LOG = """Traceback (most recent call last):
KeyboardInterrupt
FORCE_SYNC=False
print('@@CONSOLE_DONE abc')
@@SCAN_DMA before/after 10 15
@@SCAN_RATE frames/paints/span_ms/fps 21 5 1000 20.0
@@CONSOLE_DONE abc
"""


class CompareTest(TestCase):
    def verify(self, case, output):
        self.assertEqual(case, 'ur-psbt')
        self.assertNotIn('Traceback', output)
        return {'ms': 2000}

    def test_counters_and_pairs(self):
        dma = compare.parse(LOG, self.verify)
        sync = compare.parse(LOG.replace('False', 'True').replace('10 15', '10 10'), self.verify)
        self.assertEqual(dma.intervals, 20)
        self.assertTrue(sync.sync)
        with redirect_stdout(StringIO()) as out:
            compare.summarize([sync, dma, dma, sync])
        self.assertEqual(out.getvalue().count('20.00 attempts/s (2 at least 20)'), 2)
        for group in ([], [dma], [dma, dma], [sync, sync, dma, dma]):
            with self.assertRaises(ValueError):
                compare.summarize(group)

    def test_reject_inconsistent_evidence(self):
        for old, new in [
            ('10 15', '10 14'),
            ('False', 'True'),
            ('abc\n', 'abc1\n'),
            ('1000', '0'),
            ('21 5', '1 5'),
            ('1000', '3000'),
            ('FORCE_SYNC', 'X'),
        ]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                compare.parse(LOG.replace(old, new), self.verify)
