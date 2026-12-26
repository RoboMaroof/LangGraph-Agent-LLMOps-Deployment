import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from evaluation.ft17_timing import CASES, ORDER, analyze, components, schedule


def sample(name, client=10):
    ms = dict(lock=1, graph=7, interpret=0.1, resolve=0.2)
    if CASES[name][2]:
        ms.update(embed=5, retrieve=1)
    return dict(case=name, ms=ms, client_ms=client, failures=[])


class TimingTests(TestCase):
    def test_parts(self):
        parts = components(sample("forward"))
        self.assertEqual(parts.pop("client"), 10)
        self.assertAlmostEqual(sum(parts.values()), 10)
        self.assertEqual(parts["outside"], 2)

    def test_reject_invalid(self):
        for value in (float("nan"), -1):
            with self.assertRaises(ValueError):
                components(sample("forward", value))
        with self.assertRaises(ValueError):
            components(sample("forward") | {"failures": ["route"]})

    def test_groups_and_schedule(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for i, label in enumerate(ORDER, 1):
                rows = [sample(name, 12 if label == "docker" else 10) for name in schedule(1)]
                path = folder / f"1-{i}-{label}.json"
                block = dict(workers=1, samples=rows, overall={"failures": {}}, warmup={"failures": {}})
                path.write_text(json.dumps(block))
            result = analyze(folder, 1, 1)
            self.assertEqual(result["search"]["n_per_runtime"], 14)
            self.assertEqual(result["no_search"]["n_per_runtime"], 6)
            self.assertEqual(result["all"]["mean_ms"]["outside"], [2, 4, 2])
            rows.pop()
            path.write_text(json.dumps(block))
            with self.assertRaises(ValueError):
                analyze(folder, 1, 1)
