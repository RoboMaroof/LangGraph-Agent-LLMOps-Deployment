import json
import sys
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch

from evaluation import plan_probe as p


def report():
    return dict(model=p.fmt.MODEL, revision=p.REV, manifest_sha256=p.fmt.MANIFEST,
                train=dict(n=80, tokens=dict(max=682)), validation=dict(n=20, tokens=dict(max=684)))


def example(n):
    return [3]*n, [-100]*(n-1)+[3]


class ProbeTests(unittest.TestCase):
    def test_limit(self):
        p.verify(report())
        bad = report()
        bad["validation"]["tokens"]["max"] = 769
        with self.assertRaises(ValueError):
            p.verify(bad)

    def test_revision(self):
        with self.assertRaises(ValueError):
            p.verify(dict(report(), revision="main"))

    def test_schedule(self):
        rows = p.schedule([example(n) for n in range(603, 683)])
        self.assertEqual([len(x) for x, _ in rows], list(range(682, 666, -1)))

    def test_bad_mask(self):
        with self.assertRaises(ValueError):
            p.schedule([([1, 2], [-100, -100])] * 16)

    def test_failure_report(self):
        with TemporaryDirectory() as temp:
            out = Path(temp) / "result.json"
            with patch.object(sys, "argv", ["probe", temp, str(out), "--out", str(out)]):
                with self.assertRaises(ValueError):
                    p.main()
                row = json.loads(out.read_text())
                self.assertEqual((row["status"], row["smoke"]), ("failed", False))
                with self.assertRaises(FileExistsError):
                    p.main()
