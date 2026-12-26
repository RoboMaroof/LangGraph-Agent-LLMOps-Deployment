from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from evaluation import plan_bundle as b


class BundleTests(TestCase):
    def test_reject_pilot(self):
        with patch.object(b, "read", return_value=dict(status="pilot_completed", mode="pilot",
                                                        model="x", revision="x", manifest="x")):
            with self.assertRaises(ValueError):
                b.verify(Path("other.json"), {})

    def test_exclusions_and_no_overwrite(self):
        with TemporaryDirectory() as tmp, patch.object(b.plan_format, "load_data"):
            root = Path(tmp)
            for name in ("manifest.json", "train.jsonl", "validation.jsonl", "test.jsonl", ".env"):
                (root / name).write_text("dummy")
            out = root / "bundle.zip"
            b.package(root, out)
            with ZipFile(out) as f:
                self.assertIn("evaluation/plan_probe.py", f.namelist())
                self.assertFalse(any("test.jsonl" in k or ".env" in k or "plan_dataset" in k
                                     for k in f.namelist()))
            with self.assertRaises(FileExistsError):
                b.package(root, out)
