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
    def test_reader_only_motion_replays_without_claiming_live_completion(self):
        row = {
            'position_hz': 60,
            'skipped_slots': 0,
            'attempts': 4,
            'hits': 3,
            'distinct': 2,
            'symbol_trace': 'A.AB',
        }
        with patch.object(replay, 'deck', return_value=(['A', 'B'], b'', [{0}, {1}], 2)):
            self.assertEqual(list(replay.cases([row])), [(1, (30, False), 'A.AB', None)])
            for change in (
                {'replay_done': 3},
                {'distinct': 3},
                {'skipped_slots': 1},
                {'fragment': 80},
            ):
                with self.assertRaises(ValueError):
                    list(replay.cases([dict(row, **change)]))

    def test_motion_pair_requires_matching_symbols_and_verified_counts(self):
        pair = {
            'skipped_slots': 0,
            'attempts': 3,
            'both': 1,
            'base_only': 0,
            'lead_only': 1,
            'base_hits': 1,
            'base_distinct': 1,
            'base_trace': 'A..',
            'base_replay_done': 0,
            'lead_hits': 2,
            'lead_distinct': 2,
            'lead_trace': 'A.B',
            'lead_replay_done': 3,
        }
        with patch.object(replay, 'deck', return_value=(['A', 'B'], b'', [{0}, {1}], 2)):
            results = list(replay.cases([pair, pair]))
            self.assertEqual([r[0] for r in results], [1, 2, 3, 4])
            self.assertEqual([r[2] for r in results], ['A..', 'A.B'] * 2)
            self.assertTrue(all(r[3] is None for r in results))
            for change in (
                {'lead_trace': 'B.A'},
                {'base_only': 1},
                {'both': 2},
                {'lead_replay_done': 2},
            ):
                with self.assertRaises(ValueError):
                    list(replay.cases([dict(pair, **change)]))

    def test_frame_rotations_keep_misses_and_check_every_completion(self):
        equations = [{0}, {1}]
        args = (['A', 'B'], b'public', equations, 2)

        def complete(_, texts, seq, expected):
            return next((i for i in range(1, len(seq) + 1) if {1, 2} <= set(seq[:i])), 0)

        with patch.object(replay, 'replay', side_effect=complete) as reader:
            result = replay.check_orders(*args, [0, 1, 1, 2], None)
            self.assertEqual(result, (2, 8, 8, 2, 4))
            self.assertEqual(reader.call_args_list[4].args[2], [2, 1, 1, 0])
            self.assertEqual(replay.check_orders(*args, [0, 1, 1], None), (1, 6, 0, 0, 0))
        with patch.object(replay, 'replay', return_value=0), self.assertRaises(ValueError):
            replay.check_orders(*args, [1, 2], None)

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
