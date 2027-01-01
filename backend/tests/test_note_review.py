from unittest import TestCase
import json
import httpx

from engineering.note_review import review, MODEL, payload
from evaluation.trim_notes import payload as baseline
from evaluation.trim_notes_ablation import EXAMPLES


class ReviewTests(TestCase):
    lines = ["First source", "Second source", "Third source"]

    def simulate(self, *outputs):
        responses = iter(outputs)
        def respond(req):
            value = next(responses)
            if value == "fail":
                return httpx.Response(503)
            return httpx.Response(200, json={"done": True, "response": json.dumps({"line": value})})
        with httpx.Client(base_url="http://localhost", transport=httpx.MockTransport(respond)) as c:
            result = review(self.lines, c)
        self.assertEqual(result["action"], "human_review")
        self.assertEqual([s["text"] for s in result["sources"]], self.lines)
        return result

    def test_parity(self):
        expected = baseline(self.lines, MODEL)
        expected["prompt"] = EXAMPLES + expected["prompt"]
        self.assertEqual(payload(self.lines, MODEL), expected)

    def test_source(self):
        self.assertEqual(self.simulate(2, 1)["candidate"], dict(line=2, quote=self.lines[1]))
        self.assertEqual(self.simulate(1, 3)["candidate"]["line"], 1)

    def test_uncertain(self):
        for pair in [(1,1), (0,2), (2,0), (0,0)]:
            self.assertIsNone(self.simulate(*pair)["candidate"])

    def test_failed(self):
        for choice in [True, 4, "fail"]:
            result = self.simulate(1, choice)
            self.assertEqual(result["reason"], "inference_failed")
            self.assertIsNone(result["candidate"])

    def test_empty(self):
        with self.assertRaises(ValueError):
            review(["x", ""], None)
