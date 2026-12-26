from dataclasses import asdict
from unittest import TestCase

from fastapi.testclient import TestClient
import httpx

from engineering.api import create_app
from evaluation.ft17_quality import GOLD, grade, run
from ingestion.local_specs import load_specs


class FixtureStore:
    """Use all in-scope rows. This test measures no embedding or ranking performance."""
    def embed(self, question):
        return [1.0]

    def find(self, vector, variant, period):
        key = "status" if period == "current" else "revision"
        return [asdict(p) for p in load_specs() if p.variant == variant and getattr(p, key) == period]

    def close(self):
        pass


class QualityTests(TestCase):
    def setUp(self):
        self.sources = {p.requirement_id: asdict(p) for p in load_specs()}
        self.api = TestClient(create_app(FixtureStore))
        self.api.__enter__()
        self.addCleanup(self.api.__exit__, None, None, None)

    def ask(self, name):
        return self.api.post("/ask", json={"question": GOLD[name][0]}).json()

    def test_gate(self):
        report = run(self.api)
        failures = [r for r in report["cases"] if not r["passed"]]
        self.assertEqual(failures, [])
        self.assertEqual(report["passed"], 14)
        self.assertEqual(report["metrics"]["supported_text"]["total"], 10)

    def test_supported_but_irrelevant(self):
        checks = grade("current", self.ask("sport"), self.sources)
        self.assertTrue(checks["supported_text"] and checks["provenance"])
        self.assertFalse(checks["scope"])

    def test_fabricated_source(self):
        for field in ("text", "source", "line", "status"):
            body = self.ask("current")
            body["evidence"][0][field] = "invented"
            self.assertFalse(grade("current", body, self.sources)["provenance"])

    def test_wrong_numeric_claims(self):
        for old, new in [("+1.0", "-1.0"), ("0.5", "0.9"), ("3.0", "9.0")]:
            body = self.ask("forward")
            body["answer"] = body["answer"].replace(old, new)
            self.assertFalse(grade("forward", body, self.sources)["supported_text"])

    def test_wrong_card(self):
        body = self.ask("reverse")
        body["comparison"]["delta"] = "+1.0"
        self.assertFalse(grade("reverse", body, self.sources)["comparison_data"])

    def test_extra_claim(self):
        body = self.ask("finish")
        body["answer"] += " Approved for all variants."
        self.assertFalse(grade("finish", body, self.sources)["supported_text"])

    def test_invented_answer(self):
        body = self.ask("absent")
        body["answer"] = "Use ABS."
        self.assertFalse(grade("absent", body, self.sources)["non_answer"])

    def test_http_errors_count(self):
        with httpx.Client(base_url="http://test", transport=httpx.MockTransport(
                lambda request: httpx.Response(503))) as client:
            report = run(client)
        self.assertEqual(report["passed"], 0)
        self.assertEqual(report["metrics"]["scope"], {"passed": 0, "total": 10})
