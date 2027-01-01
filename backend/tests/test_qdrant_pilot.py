import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

import numpy as np

from ingestion.qdrant_pilot import current_only, summary, index, search
from ingestion.local_specs import load_specs


class PilotTests(unittest.TestCase):
    def test_explicit_current(self):
        self.assertTrue(current_only("Current base nominal gap?"))
        self.assertFalse(current_only("Compare revisions A and B"))
        self.assertFalse(current_only("concurrent changes"))

    def test_complete_coverage(self):
        rows = [dict(action="compare", evidence=["a", "b"], ids=["a", "x"]),
                dict(action="answer", evidence=["c"], ids=["x", "c"]),
                dict(action="abstain", evidence=[], ids=["a", "x"])]
        self.assertEqual(summary(rows), dict(n=2, recall_at_2=.75, mrr_at_2=.75, complete=1))

    def test_persistent_filter_and_reindex(self):
        from qdrant_client import QdrantClient
        docs = load_specs()
        vectors = np.eye(len(docs), 384, dtype=np.float32)
        encoder = Mock()
        encoder.encode.return_value = vectors
        with TemporaryDirectory() as tmp:
            db = QdrantClient(path=str(Path(tmp) / "db"))
            try:
                name = index(db, docs, encoder)
                self.assertEqual(name, index(db, docs, encoder))
            finally:
                db.close()
            db = QdrantClient(path=str(Path(tmp) / "db"))
            try:
                self.assertEqual(db.count(collection_name=name, exact=True).count, 6)
                q = vectors[0] + 0.5 * vectors[2]
                self.assertEqual(search(db, name, q, False)[0][0], "FT17-base-A-01")
                self.assertEqual(search(db, name, q, True)[0][0], "FT17-base-B-01")
            finally:
                db.close()
