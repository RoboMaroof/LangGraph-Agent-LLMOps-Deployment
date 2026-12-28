"""Model-free tests for paired retrieval measurements."""
import hashlib
import json
import unittest
from unittest.mock import patch
import numpy as np
from evaluation.trim_cpu import check, trim_depth, trim_live, trim_policy, verify


class Encoder:
    def encode(self, texts, queries=False):
        return np.zeros((len(texts), 3))


def predict(pairs):
    return list(range(len(pairs)))


class TrimCPU(unittest.TestCase):
    def setUp(self):
        self.texts, self.rows = check.cases()
        self.summary = check.run(self.texts, self.rows, Encoder(), predict)

    def test_membership_and_exclusions(self):
        for row in self.rows:
            self.assertEqual(row['base'][:5][::-1], row['reranked'][:5])
            self.assertEqual(row['base'][5:], row['reranked'][5:])
            self.assertEqual(bool(row['evidence']), bool(row['after']))
        self.assertEqual(self.summary['before']['complete5'], self.summary['after']['complete5'])

    def test_invalid_scores(self):
        with self.assertRaises(ValueError):
            check.run(self.texts, self.rows, Encoder(), lambda pairs: [float('nan')]*5)

    def test_router(self):
        self.assertTrue(trim_policy.wide('Compare trim revisions'))
        self.assertFalse(trim_policy.wide('What is the gloss target?'))

    def test_depth(self):
        sweep = trim_depth.sweep(self.texts, self.rows[:20], predict)
        self.assertEqual(sweep['changed_top5_vs_original'], [])
        for k in (5, 10, 20):
            self.assertTrue(all(len(x['order']) == k for x in sweep['results'][k]))

    @patch.object(trim_live, 'snapshot', return_value={})
    def test_live_and_corruption(self, snapshot):
        data = trim_live.bench(self.texts, self.rows[:20], Encoder(), predict, 3)
        src = dict(rows=self.rows)
        sha = hashlib.sha256(json.dumps(src).encode()).hexdigest()
        data.update(source_sha256=sha, encoder=check.MODEL, ranker=check.RANKER, threads=4, rounds=3)
        seen = verify.verify_live(data, src, sha, 4)
        self.assertEqual(len(seen), 180)
        self.assertEqual([data['summary'][p]['pairs_per_round'] for p in trim_live.POLICIES],
                         [120, 110, 200])
        data['rows'][0]['ranked'][0] = 'unknown'
        with self.assertRaises(ValueError):
            verify.verify_live(data, src, sha, 4)
