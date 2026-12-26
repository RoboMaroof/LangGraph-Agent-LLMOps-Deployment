import json
from unittest import TestCase

import httpx
from evaluation.trim_notes import CASES, payload
from evaluation.trim_notes_ablation import MODES, run, score


class DiagnosticTests(TestCase):
    def simulate(self, choice):
        sent = []

        def handler(request):
            sent.append(json.loads(request.content))
            return httpx.Response(200, json={"done": True, "response": json.dumps({"line": choice})})

        with httpx.Client(base_url="http://localhost", transport=httpx.MockTransport(handler)) as client:
            result = run(client, "test")
        return result, sent

    def test_arms(self):
        report, sent = self.simulate(0)
        self.assertEqual(len(sent), 48)
        for i, (_, lines, _) in enumerate(CASES):
            batch = sent[4*i:4*i+4]
            original = payload(lines, "test")
            self.assertIn(original, batch)
            self.assertEqual(len({(b["prompt"], str(b["format"])) for b in batch}), 4)
            self.assertTrue(all(b["prompt"].endswith(original["prompt"]) for b in batch))
        for mode in MODES:
            self.assertEqual(report["summary"][mode]["missed_release"], 6)
            self.assertEqual(report["summary"][mode]["exact"], 6)

    def test_invalid(self):
        report, _ = self.simulate(True)
        for s in report["summary"].values():
            self.assertEqual((s["invalid"], s["correct_withhold"]), (12, 0))

    def test_wrong_selection(self):
        s = score([dict(expected=2, line=1), dict(expected=0, line=1)])
        self.assertEqual((s["wrong_line"], s["false_release"]), (1, 1))
