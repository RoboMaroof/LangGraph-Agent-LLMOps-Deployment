import unittest
from unittest.mock import patch

from evaluation import plan_memorize as m, plan_probe


class MemorizeTests(unittest.TestCase):
    def test_selection(self):
        rows = [dict(target=dict(name="unused")) for _ in range(20)]
        for i, name in zip(m.IDS, m.ACTIONS):
            rows[i-1]["target"]["name"] = name
        with patch.object(m, "subset", return_value=rows):
            self.assertEqual(len(m.select(rows)), plan_probe.ACCUM)
            rows.reverse()
            with self.assertRaises(ValueError):
                m.select(rows)

    def test_repeated_call(self):
        rows = [dict(ended=True, exact=True, raw="<tool_call>") for _ in m.IDS]
        rows[2].update(ended=False, exact=False, raw="<tool_call>" * 3)
        result = m.outcomes(dict(rows=rows))
        self.assertEqual(result["multiple_ids"], [5])
        self.assertEqual(result["unfinished_ids"], [5])
        self.assertNotIn(5, result["exact_ids"])

    def test_missing(self):
        with self.assertRaises(ValueError):
            m.outcomes(dict(rows=[]))

    def test_exclusive(self):
        with patch("sys.argv", ["probe", "d", "f", "--out", "x", "--pilot", "--memorize"]):
            with self.assertRaises(SystemExit):
                plan_probe.main()


class CurveTests(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual(m.milestones(False), (10,))
        self.assertEqual(m.milestones(True), (10, 20, 30))

    def test_stop_counts(self):
        rows = [dict(gold=dict(name=name), exact=i == 8, raw="", ended=True)
                for i, name in zip(m.IDS, m.ACTIONS)]
        scores = dict(exact=1, unnecessary=1, invalid_on_stop=1)
        point = m.record(10, dict(rows=rows, scores=scores))
        self.assertEqual(point["correct_stops"], 1)
        self.assertEqual(point["exact_ids"], [8])

    def test_restores_training(self):
        from unittest.mock import MagicMock
        torch, model = MagicMock(), MagicMock()
        with self.assertRaises(ValueError):
            m.intermediate(torch, model, lambda: int("bad"))
        model.train.assert_called_once_with()
        torch.random.fork_rng.assert_called_once_with(devices=[0])

    def test_mode(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            with patch("sys.argv", ["probe", "d", "f", "--out", tmp + "/r.json", "--curve"]):
                with patch.object(plan_probe, "run") as run:
                    plan_probe.main()
                    args = run.call_args.args[0]
                    self.assertTrue(args.memorize and args.curve)
                    self.assertFalse(args.pilot or args.smoke)
