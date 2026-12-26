import unittest
from unittest.mock import patch, Mock

from evaluation import plan_live as live, plan_probe


class LiveTests(unittest.TestCase):
    def setUp(self):
        self.calls = []

    def fake(self, port, path, body):
        self.calls.append((path, body))
        return {"experiment": {"experiment_id": "1"}, "run": {"info": {"run_id": "test"}}}

    def test_check(self):
        with patch.object(live, "request", self.fake):
            live.check(5000)
        self.assertEqual(self.calls[-1][1]["status"], "FINISHED")
        self.assertEqual(self.calls[-2][1]["metrics"][0]["key"], "connection_ok")

    def test_failed(self):
        with patch.object(live, "request", self.fake), self.assertRaises(ValueError):
            with live.session(5000, "test", {}, {}):
                raise ValueError
        self.assertEqual(self.calls[-1][1]["status"], "FAILED")

    def test_wrong_mode(self):
        with patch("sys.argv", ["probe", "d", "f", "--out", "unused", "--curve", "--mlflow-port", "5000"]):
            with self.assertRaises(SystemExit):
                plan_probe.main()

    def test_matched(self):
        row = dict(gold=dict(name="compare"), prediction=None, exact=False)
        log = Mock()
        with patch("evaluation.plan_loss.measure", side_effect=[
                dict(overall=dict(example_mean=x, token_mean=x)) for x in (1, 2)]) as measure:
            values = live.measure(log, 10, {"rows": [row]}, None, None, {},
                                  {"train": [1], "validation": [2]}, None)
        self.assertEqual(measure.call_count, 2)
        self.assertEqual(values["train_loss_example_mean"], 1)
        self.assertEqual(values["validation_loss_example_mean"], 2)
        self.assertEqual(values["validation_exact_compare"], 0)
        log.assert_called_once_with(10, values)
