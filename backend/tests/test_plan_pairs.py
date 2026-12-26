import unittest
from evaluation.plan_pairs import pair


class PairTests(unittest.TestCase):
    def setUp(self):
        self.call = dict(id=1, question="q", gold=dict(name="ask"), exact=False)
        self.loss = dict(id=1, action="ask", tokens=15, loss=1.0)

    def test_lower_loss_does_not_change_boolean(self):
        row, = pair([self.call], [self.call], [self.loss], [dict(self.loss, loss=0.1)])
        self.assertFalse(row["pilot_exact"])
        self.assertLess(row["pilot_loss"], row["base_loss"])

    def test_missing(self):
        with self.assertRaises(ValueError):
            pair([self.call], [self.call], [self.loss], [])

    def test_wrong_case(self):
        for change in (dict(id=2), dict(tokens=16), dict(action="review")):
            with self.assertRaises(ValueError):
                pair([self.call], [self.call], [self.loss], [dict(self.loss, **change)])
