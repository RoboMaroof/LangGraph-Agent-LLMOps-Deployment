from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

import httpx
from fastapi.testclient import TestClient

from engineering.api import create_app


def sample(name):
    path = Path(__file__).resolve().parents[2] / "examples" / "engineering"
    return (path / f"review-{name}.txt").read_text(encoding="utf-8").splitlines()


class ReviewAPI(TestCase):
    def setUp(self):
        self.store = Mock()
        self.client = TestClient(create_app(lambda: self.store))
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        mock = patch("engineering.note_review.infer", side_effect=AssertionError("Unexpected inference"))
        self.infer = mock.start()
        self.addCleanup(mock.stop)

    def post(self, lines, status=200):
        r = self.client.post("/review-notes", json={"lines": lines})
        self.assertEqual(r.status_code, status)
        self.assertEqual(r.headers["cache-control"], "no-store")
        self.assertEqual(r.json()["action"], "human_review")
        self.assertEqual([x["text"] for x in r.json()["sources"]], lines)
        self.store.embed.assert_not_called()
        self.store.find.assert_not_called()
        return r.json()

    def test_conflict_skips_model(self):
        d = self.post(sample("conflict"))
        self.assertEqual((d["reason"], d["flagged_lines"]), ("multiple_claims", [1, 2]))
        self.assertIsNone(d["candidate"])
        self.assertEqual(d["checks"], [])
        self.infer.assert_not_called()

    def test_snapshot_replay(self):
        self.infer.side_effect = [2, 0]
        d = self.post(sample("snapshot"))
        self.assertEqual(d["reason"], "order_disagreement")
        self.assertEqual([x["source"] for x in d["checks"]], [2, 0])
        self.assertIsNone(d["candidate"])

    def test_consistent_then_withheld(self):
        lines = sample("snapshot")
        self.infer.side_effect = [2, 1, 0, 0]
        a, b = self.post(lines), self.post(lines)
        self.assertEqual(a["candidate"], {"line": 2, "quote": lines[1]})
        self.assertNotEqual(a["trace_id"], b["trace_id"])
        self.assertEqual(b["reason"], "both_withheld")
        self.assertIsNone(b["candidate"])

    def test_failed_second_pass(self):
        self.infer.side_effect = [2, httpx.ConnectError("offline")]
        d = self.post(sample("snapshot"), 503)
        self.assertIsNone(d["candidate"])
        self.assertEqual(d["reason"], "inference_failed")

    def test_validation(self):
        for lines in [["a"], ["a", " "], ["a", "b\n"], ["x"] * 13, ["a", "x"*301]]:
            self.assertEqual(self.client.post("/review-notes", json={"lines": lines}).status_code, 422)
        self.infer.assert_not_called()
