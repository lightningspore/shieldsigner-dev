# SPDX-License-Identifier: MIT
"""Ordered fixture replay without bench hardware or rendering dependencies."""

import csv
import io
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import optical_replay as replay
import optical_sweep as sweep


class PublicReplayTests(unittest.TestCase):
    def test_mixed_profile_has_one_deck_and_rotates_phase(self):
        scenes = list(sweep.schedule('mixed', 1))
        self.assertEqual([v[2] for v in scenes], [200, 217, 234, 251, 268, 285])
        out = io.StringIO()
        with patch.object(sweep, 'deck', return_value=(['0\n0'] * 12, [], '')) as deck:
            self.assertEqual(sweep.run('mixed', 1, out, None), 0)
        deck.assert_called_with('ur-psbt', 30, mixed=True)
        self.assertEqual(
            [r['profile'] for r in csv.DictReader(io.StringIO(out.getvalue()))], ['mixed'] * 6
        )

    def test_rank_ignores_dependent_reads_and_counts_missed_attempts(self):
        rows = [{0, 1}, {1, 2}, {0, 2}, {0, 1, 2}]
        self.assertEqual(replay.rank(rows, [1, 0, 2, 1, 2, 3], 3), (0, 2))
        self.assertEqual(replay.rank(rows, [1, 0, 2, 1, 2, 3, 4, 1], 3), (7, 3))

    def test_cases_reject_inconsistent_trace_before_generating_gate(self):
        sample = dict(
            case='ur-psbt',
            fragment=30,
            symbols=3,
            attempts=4,
            hits=3,
            seen_mask=5,
            outcome='partial',
            symbol_trace='A.CA',
        )
        with patch.object(replay, 'deck', return_value=(['a', 'b', 'c'],)):
            self.assertEqual(list(replay.cases([sample])), [(1, (30, False), 'A.CA', 0)])
            for change in (
                dict(symbol_trace='A.DA'),
                dict(hits=1),
                dict(seen_mask=1),
                dict(attempts=3),
                dict(symbols=4),
                dict(outcome='invalid'),
            ):
                with self.assertRaises(ValueError):
                    list(replay.cases([dict(sample, **change)]))
