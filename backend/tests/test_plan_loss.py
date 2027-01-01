import unittest
from evaluation import plan_loss as m


class LossTests(unittest.TestCase):
    def test_weighting(self):
        s = m.aggregate([dict(loss=1, tokens=1), dict(loss=3, tokens=3)])
        self.assertEqual((s["example_mean"], s["token_mean"]), (2, 2.5))

    def test_invalid(self):
        for rows in ([], [dict(loss=float("nan"), tokens=1)], [dict(loss=1, tokens=0)]):
            with self.assertRaises(ValueError):
                m.aggregate(rows)

    def test_splits_and_sign(self):
        calls = []

        def fake(split):
            calls.append(split)
            return dict(overall=m.aggregate([dict(tokens=1, loss=len(calls))]))

        result = m.paired(fake)
        self.assertEqual(calls, ["train", "validation"])
        self.assertEqual(result["validation_minus_train"]["example_mean"], 1)

    def test_adapter(self):
        saved = dict(reproduced=True, adapter_sha256="abc")
        m.verify(saved, "abc")
        with self.assertRaises(ValueError):
            m.verify(saved, "xyz")
        with self.assertRaises(ValueError):
            m.verify(dict(saved, reproduced=False), "abc")
