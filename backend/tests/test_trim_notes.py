import json
from unittest import TestCase
import httpx
from evaluation.trim_notes import CASES, evaluate, payload


class NotesTests(TestCase):
    def simulate(self, value):
        transport = httpx.MockTransport(lambda r: httpx.Response(200, json={
            "done": True, "response": json.dumps({"line": value})}))
        with httpx.Client(base_url="http://localhost", transport=transport) as c:
            return evaluate(c, "test")

    def test_reference(self):
        self.assertEqual(sum(g > 0 for _, _, g in CASES), 6)
        self.assertEqual(evaluate(None, "test")["summary"]["rules"]["exact"], 9)

    def test_invalid_is_not_abstention(self):
        for v in (True, -1, 4, "1"):
            stats = self.simulate(v)["summary"]["model"]
            self.assertEqual((stats["invalid"], stats["correctly_withheld"]), (12, 0))

    def test_references(self):
        result = self.simulate(1)
        for row in result["rows"]:
            self.assertEqual(row["model_quote"], row["lines"][0])
        self.assertEqual(result["summary"]["model"]["false_release"], 6)

    def test_no_labels(self):
        body = payload(["Source text"], "test")
        self.assertIn("1. Source text", body["prompt"])
        self.assertNotIn("expected", body["prompt"])
