import os
from unittest import TestCase
from unittest.mock import patch

from evaluation.ft17_runtime import ORDER, deltas, rss, summarize_block


def blocks():
    return [dict(runtime=name, clients=1, passed_s=v, p50_ms=10, p95_ms=20,
                 rss_after_mib=100) for name, v in zip(ORDER, (90, 70, 90, 110))]


class RuntimeTests(TestCase):
    def test_relative_and_missing(self):
        rows = blocks()
        rows[1]["rss_after_mib"] = None
        self.assertEqual(deltas(rows), dict(passed_s=-20, p50_ms=0, p95_ms=0, rss_after_mib=None))

    def test_mismatch(self):
        rows = blocks()
        with self.assertRaises(ValueError):
            deltas(rows[:-1])
        rows[2]["clients"] = 4
        with self.assertRaises(ValueError):
            deltas(rows)

    def test_failures(self):
        for which in ("warmup", "overall"):
            run = {k: dict(passed=10, attempts=10, failures={}) for k in ("warmup", "overall")}
            run[which]["passed"] = 9
            with self.assertRaises(ValueError):
                summarize_block("native", run, 100)

    def test_rss(self):
        with patch("pathlib.Path.read_text", return_value="VmRSS: 2048 kB\n"):
            self.assertEqual(rss(os.getpid()), 2)
        with patch("pathlib.Path.read_text", side_effect=PermissionError):
            self.assertIsNone(rss(os.getpid()))
