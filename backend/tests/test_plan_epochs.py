import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import MagicMock, patch

from evaluation import plan_epochs as e, plan_probe


def point(loss, exact, calls=1):
    return dict(validation_loss_example_mean=loss, validation_exact=exact,
                validation_unnecessary_count=calls)


class EpochTests(TestCase):
    def test_keep_base(self):
        d = e.decide([point(.72, .30), point(.38, .20)], 2)
        self.assertEqual((d["best_epoch"], d["lowest_loss_epoch"]), (0, 1))

    def test_patience(self):
        rows = [point(.6, .2), point(.5, .3), point(.5, .4), point(.7, .5)]
        self.assertFalse(e.decide(rows[:3], 2)["stop"])
        self.assertTrue(e.decide(rows, 2)["stop"])
        self.assertFalse(e.decide(rows + [point(.4, .3)], 2)["stop"])

    def test_ties(self):
        self.assertEqual(e.decide([point(.2, .5, 2), point(.3, .5, 1)], 2)["best_epoch"], 1)
        self.assertEqual(e.decide([point(.2, .5), point(.2, .5)], 2)["best_epoch"], 0)

    def test_nan(self):
        with self.assertRaises(ValueError):
            e.decide([point(float("nan"), .2)], 2)

    def test_full_schedule(self):
        with TemporaryDirectory() as tmp:
            args = SimpleNamespace(integration=False, epochs=5, patience=2, out=Path(tmp)/"new.json")
            g = dict(train=list(range(80)), validation=list(range(20)))
            result = {}
            _, _, batch = e.prepare(g, g["train"], args, result)
            self.assertEqual(len(batch), 400)
            self.assertEqual(batch[:80], e.plan_pilot.order(80, 8))
            for order in result["epoch_orders"]:
                self.assertEqual(sorted(order), g["train"])
            with self.assertRaises(FileExistsError):
                e.prepare(g, g["train"], args, {})

    def test_integration_exclusive(self):
        with patch("sys.argv", ["probe", "d", "f", "--integration", "--epochs", "2", "--out", "x"]):
            with self.assertRaises(SystemExit):
                plan_probe.main()

    def test_checkpoint(self):
        torch, model, log = MagicMock(), MagicMock(), MagicMock()
        torch.cuda.max_memory_allocated.return_value = 2**20
        torch.cuda.max_memory_reserved.return_value = 2**21
        def save(path, **kw):
            (Path(path)/"adapter_model.safetensors").write_bytes(b"mock")
        model.save_pretrained.side_effect = save
        result = dict(history=[], mode="epochs", patience=2)
        with TemporaryDirectory() as tmp, patch.object(e, "evaluate", side_effect=[
                (point(.6, .2), {}), (point(.4, .5), {})]):
            for step in (0, 10):
                self.assertFalse(e.checkpoint(torch, model, None, None, {}, None,
                                              Path(tmp), result, log, step))
            self.assertEqual(log.call_count, 2)
            self.assertEqual(model.save_pretrained.call_count, 1)
            data = json.loads((Path(tmp)/"progress.json").read_text())
            self.assertEqual(data["selection"]["selected"], "epoch-01")
            self.assertTrue((Path(tmp)/"epoch-00"/"scores.json").exists())

    def test_no_selection_in_integration(self):
        torch, model = MagicMock(), MagicMock()
        torch.cuda.max_memory_allocated.return_value = 0
        torch.cuda.max_memory_reserved.return_value = 0
        result = dict(history=[], mode="integration")
        with TemporaryDirectory() as tmp, patch.object(e, "evaluate", return_value=(point(.1, 1), {})):
            e.checkpoint(torch, model, None, None, {}, None, Path(tmp), result, None, 0)
            self.assertNotIn("selection", result)

    def test_false_stop(self):
        row = dict(gold=dict(name="compare"), prediction=dict(name="unsupported"), exact=False)
        with patch.object(e.plan_loss, "measure", return_value=dict(overall=dict(example_mean=.2, token_mean=.1))), \
                patch.object(e.plan_pilot, "evaluate", return_value=dict(rows=[row])):
            metrics, _ = e.evaluate(MagicMock(), None, None, dict(validation=[1]), None)
            self.assertEqual(metrics["validation_false_stop_count"], 1)
            self.assertEqual(metrics["validation_unnecessary_count"], 0)
