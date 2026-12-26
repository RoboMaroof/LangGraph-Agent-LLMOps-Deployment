from unittest import TestCase
from unittest.mock import Mock
import numpy as np
from evaluation.trim_retrieval import load, measure, run


class TrimTests(TestCase):
    def test_counts(self):
        docs, cases = load()
        self.assertEqual((len(docs), len(cases)), (84, 25))
        self.assertEqual(sum(c["action"] == "retrieve" for c in cases), 20)

    def test_partial(self):
        self.assertEqual(measure(list("abcdef"), ["b", "f"]),
                         dict(recall5=.5, rr5=.5, complete5=0, recall20=1))

    def test_negative(self):
        self.assertEqual(measure(["x"], []), {})

    def test_missed_candidate(self):
        self.assertEqual(measure(list(range(21)), [20])["recall20"], 0)

    def test_no_label_leakage(self):
        model = Mock()
        model.encode.side_effect = lambda xs, **kw: np.ones((len(xs), 2))
        result = run(model)
        docs, cases = load()
        self.assertEqual(model.encode.call_args_list[0].args[0], [d.embedding_text() for d in docs])
        self.assertEqual(model.encode.call_args_list[1].args[0], [c["question"] for c in cases])
        self.assertEqual(result["scored"], 20)
        self.assertTrue(all(len(row["candidates"]) == 20 for row in result["rows"]))
