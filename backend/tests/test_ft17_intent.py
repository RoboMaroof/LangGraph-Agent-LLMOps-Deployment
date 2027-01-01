from unittest import TestCase
from unittest.mock import patch
from pydantic import ValidationError
from app.ft17_intent import Intent, canonical, infer, run, PROBES


class IntentTests(TestCase):
    def test_invalid(self):
        with self.assertRaises(ValidationError):
            Intent(field="gap", variant="race", period="B")

    def test_uncertain(self):
        self.assertIsNone(canonical(Intent(field="unknown", variant="sport", period="B")))

    def test_reverse(self):
        self.assertEqual(canonical(Intent(field="gap", variant="base", period="B_to_A")), "base gap B to A")

    @patch("app.ft17_intent.httpx.post")
    def test_schema(self, post):
        post.return_value.json.return_value = dict(done=True, response='{"field":"finish","period":"B","variant":"sport"}')
        self.assertEqual(infer("sport surface").variant, "sport")
        self.assertIn("format", post.call_args.kwargs["json"])

    def test_wrong_plan_can_still_abstain(self):
        rows = [dict(question=p[0], sources=[]) for p in PROBES]
        results = run(rows, lambda q: Intent(field="gap", variant="base", period="A"))
        self.assertFalse(results[0]["intent_exact"])
        self.assertTrue(results[0]["hybrid_match"])
