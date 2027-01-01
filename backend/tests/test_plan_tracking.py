from unittest import TestCase
from unittest.mock import MagicMock

from evaluation import plan_tracking as t


class TrackingTests(TestCase):
    def test_update(self):
        u = dict(step=1, loss=0.5, grad_norm=1, seconds=3)
        self.assertEqual(t.history(dict(updates=[u]))[1]["fit_loss"], 0.5)
        for bad in (dict(u, step=2), dict(u, loss=float("nan"))):
            with self.assertRaises(ValueError):
                t.history(dict(updates=[bad]))

    def test_disjoint(self):
        rows = [dict(gold=dict(name="clarify"), prediction=None, exact=False)]
        values = t.generated(rows, "seen_")
        self.assertEqual(values["seen_invalid_on_stop_count"], 1)
        self.assertEqual(values["seen_unnecessary_count"], 0)
        self.assertFalse(any(k.startswith("validation") for k in values))

    def test_existing(self):
        c = MagicMock()
        c.search_runs.return_value = [MagicMock()]
        self.assertEqual(t.publish(c, "1", {})[0], "existing")
        c.create_run.assert_not_called()

    def test_failed(self):
        c = MagicMock()
        c.search_runs.return_value = []
        c.log_metric.side_effect = RuntimeError
        with self.assertRaises(RuntimeError):
            t.publish(c, "1", dict(name="x", params={}, metrics={1: {"x": 0}}))
        c.set_terminated.assert_called_once_with(c.create_run.return_value.info.run_id, status="FAILED")
