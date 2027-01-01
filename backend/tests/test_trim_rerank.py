from unittest import TestCase
from unittest.mock import patch
import numpy as np
from evaluation.trim_retrieval import run
from evaluation.trim_rerank import metrics, rerank, validate, main


class Fixed:
    def encode(self, texts, queries=False):
        return np.ones((len(texts), 1))


class RerankTests(TestCase):
    def test_partial(self):
        m = metrics(list("abcdef"), ["a", "e"])
        self.assertEqual((m["rr5"], m["complete3"], m["complete5"]), (1, 0, 1))
        self.assertNotIn("hit1_single", m)
        self.assertEqual(metrics(["a"], []), {})
        self.assertEqual(metrics(["a"], ["b"])["hit1_single"], 0)

    def test_ties_and_inputs(self):
        def predict(pairs):
            self.assertEqual(pairs, [("q", "A"), ("q", "B"), ("q", "C")])
            return [1, 1, 2]
        ids, _ = rerank(dict(candidates=list("abc"), question="q", evidence=["b"]),
                        dict(a="A", b="B", c="C"), predict)
        self.assertEqual(ids, list("cab"))

    def test_invalid(self):
        for values in ([], [float("nan")]):
            with self.assertRaises(ValueError):
                rerank(dict(candidates=["a"], question="q"), {"a": "A"}, lambda _: values)

    def test_integrity(self):
        data = run(Fixed())
        validate(data)
        data["rows"][0]["candidates"][0] = data["rows"][0]["candidates"][1]
        with self.assertRaises(ValueError):
            validate(data)

    def test_cli(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import MagicMock
        fake = MagicMock()
        fake.CrossEncoder.return_value.predict.return_value = list(range(20))
        with tempfile.TemporaryDirectory() as folder:
            src, dst = Path(folder)/"input", Path(folder)/"output"
            src.write_text(json.dumps(run(Fixed())))
            with patch.dict("sys.modules", {"sentence_transformers": fake}), patch(
                "sys.argv", ["test", str(src), "--out", str(dst)]
            ), patch("builtins.print"):
                main()
            report = json.loads(dst.read_text())
            self.assertEqual(report["before"]["recall20"], report["after"]["recall20"])
            self.assertEqual(len(report["rows"]), 25)
