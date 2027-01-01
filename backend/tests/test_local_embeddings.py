import unittest
from unittest.mock import Mock
import numpy as np

from ingestion.compare_embeddings import compare, metrics
from providers.local_embeddings import LocalEmbeddings, PREFIX


class EmbeddingTests(unittest.TestCase):
    def test_prefix(self):
        encoder = Mock()
        encoder.encode.return_value = np.eye(1, 384)
        model = LocalEmbeddings(encoder=encoder)
        model.encode(["gap"])
        self.assertEqual(encoder.encode.call_args.args[0], ["gap"])
        model.encode(["gap"], queries=True)
        self.assertEqual(encoder.encode.call_args.args[0], [PREFIX + "gap"])

    def test_invalid_embeddings(self):
        encoder = Mock()
        model = LocalEmbeddings(encoder=encoder)
        for v in [np.zeros((1, 384)), np.eye(1, 3), np.full((1, 384), np.nan)]:
            encoder.encode.return_value = v
            with self.assertRaises(ValueError):
                model.encode(["gap"])

    def test_partial_hit(self):
        self.assertEqual(metrics(["x", "a", "b"], ["a", "b"]), (0.5, 0.5))

    def test_miss(self):
        self.assertEqual(metrics(["x", "y", "a"], ["a"]), (0.0, 0.0))

    def test_full_comparison(self):
        encoder = Mock()
        encoder.encode.side_effect = lambda texts, **kw: np.tile(np.eye(1, 384), (len(texts), 1))
        result = compare(LocalEmbeddings(encoder=encoder))
        self.assertEqual(encoder.encode.call_count, 3)
        for report in result.values():
            self.assertEqual(report["n"], 5)
            self.assertEqual(len(report["rows"]), 7)
            self.assertEqual(report["rows"][0]["ranking"][0][0], "FT17-base-A-01")
            for row in report["rows"]:
                self.assertEqual("rr" in row, row["action"] in ("answer", "compare"))
