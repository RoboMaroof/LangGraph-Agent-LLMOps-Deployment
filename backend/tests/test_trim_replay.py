from unittest import TestCase
import numpy as np
from evaluation.trim_retrieval import run
from evaluation.trim_replay import RANKER, restrict, replay


class Fixed:
    def encode(self, texts, queries=False):
        return np.ones((len(texts), 1))


class ReplayTests(TestCase):
    def test_order(self):
        self.assertEqual(restrict(list("abcdefg"), list("gefdcba")), list("edcbafg"))

    def test_bad_permutation(self):
        with self.assertRaises(ValueError):
            restrict(list("abcdef"), list("abcdee"))

    def test_replay(self):
        data = run(Fixed())
        data["reranker"] = RANKER
        for r in data["rows"]:
            r["reranked"] = r["candidates"][::-1]
            r["reranked_scores"] = list(range(20, 0, -1))
        result = replay(data)
        self.assertEqual(len(result["rows"]), 25)
        for r in result["rows"]:
            self.assertEqual(set(r["orders"]["bge"][:5]), set(r["orders"]["mini5"][:5]))
            for key in ("complete5", "recall5"):
                self.assertEqual(r["bge"].get(key), r["mini5"].get(key))
        self.assertEqual(sum(bool(r["mini5"]) for r in result["rows"]), 20)
