from unittest import TestCase
import numpy as np
from evaluation.profile_embeddings import measure, min_cosine, schedule


class ProfileTests(TestCase):
    def test_schedule(self):
        self.assertEqual(list(schedule(2)), list(schedule(2)))
        self.assertEqual(len(set(schedule(1))), 7)

    def test_warmup(self):
        class Encoder:
            calls = 0

            def encode(self, texts, queries):
                assert queries and len(texts) == 1
                self.calls += 1
                return np.array([[1., 0.]])
        model = Encoder()
        result = measure(model, 2)
        self.assertEqual(model.calls, 21)
        self.assertEqual(result["latency_ms"]["n"], 14)

    def test_direction(self):
        ref = {"gap": [1., 0.]}
        self.assertEqual(min_cosine(ref, ref), 1.)
        self.assertEqual(min_cosine(ref, {"gap": [0., 1.]}), 0.)
        with self.assertRaises(ValueError):
            min_cosine(ref, {})
