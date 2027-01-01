"""Offline fixture tests. Run with unittest discover from the repository root."""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import bge_setup as b
from stage_model import stage


class RepositoryLock(unittest.TestCase):
    def test_committed_lock(self):
        self.assertEqual(set(b.locked()), set(b.FILES))


class Setup(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.p = Path(temp.name)
        self.hub = self.p / "hub"
        self.root = self.hub / b.KEY
        self.data = {name: name.encode() for name in b.FILES}
        self.hashes = {k: hashlib.sha256(v).hexdigest() for k, v in self.data.items()}
        lock = patch.object(b, "LOCK", self.p / "lock.json")
        lock.start()
        self.addCleanup(lock.stop)
        b.LOCK.write_text(json.dumps(dict(model=b.MODEL, revision=b.REV, sha256=self.hashes)))
        net = patch.object(b, "urlopen", side_effect=lambda url, timeout:
                           io.BytesIO(self.data[url.split(b.REV + "/")[1]]))
        self.fetch = net.start()
        self.addCleanup(net.stop)

    def test_fetch_reuse_stage(self):
        b.prepare(self.hub, True)
        b.prepare(self.hub, True)
        b.prepare(self.hub)
        stage(self.hub, self.p / "out")
        self.assertEqual(self.fetch.call_count, 10)

    def test_offline_empty(self):
        with self.assertRaises(FileNotFoundError):
            b.prepare(self.hub)
        self.fetch.assert_not_called()

    def test_interrupted(self):
        self.fetch.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            b.prepare(self.hub, True)
        self.assertEqual(list(self.hub.iterdir()), [])

    def test_corrupt_download(self):
        self.data["model.safetensors"] = b"broken"
        with self.assertRaises(ValueError):
            b.prepare(self.hub, True)
        self.assertFalse(self.root.exists())

    def test_corrupt_cache(self):
        b.prepare(self.hub, True)
        (self.root / "snapshots" / b.REV / "vocab.txt").write_bytes(b"bad")
        with self.assertRaises(ValueError):
            stage(self.hub, self.p / "out")
        with self.assertRaises(ValueError):
            b.prepare(self.hub, True)
        self.assertEqual(self.fetch.call_count, 10)

    def test_report(self):
        b.prepare(self.p / "hf/hub", True)
        b.LOCK.unlink()
        (self.p / "report.json").write_text(json.dumps(dict(
            revision=b.REV, files=10, pinned_check="passed")))
        path = self.p / "hashes.json"
        path.write_text(json.dumps(dict(image=self.hashes, download={})))
        with self.assertRaises(ValueError):
            b.import_report(self.p)
        self.assertFalse(b.LOCK.exists())
        path.write_text(json.dumps(dict(image=self.hashes, download=self.hashes)))
        b.import_report(self.p)
        b.import_report(self.p)
        self.assertEqual(b.locked(), self.hashes)
