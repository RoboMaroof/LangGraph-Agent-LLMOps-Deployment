from dataclasses import asdict
from unittest import TestCase

from fastapi.testclient import TestClient

from engineering.api import create_app
from engineering.service import Assistant
from ingestion.local_specs import load_specs


class FixtureStore:
    def __init__(self):
        self.docs = [asdict(p) for p in load_specs()]
        self.calls = []
        self.closed = False

    def embed(self, q):
        self.calls.append(q)
        return [1.0]

    def find(self, vector, variant, period):
        key = "status" if period == "current" else "revision"
        return [p for p in self.docs if p["variant"] == variant and p[key] == period]

    def close(self):
        self.closed = True


class ServiceTests(TestCase):
    def setUp(self):
        self.store = FixtureStore()
        self.ask = Assistant(self.store).ask

    def test_reverse(self):
        result = self.ask("Base clearance from revision B to revision A")
        self.assertIn("-1.0 mm", result["answer"])
        self.assertEqual(len(result["searches"]), 2)
        self.assertEqual(len(self.store.calls), 1)

    def test_clarify(self):
        self.assertEqual(self.ask("Latest gap?")["action"], "clarify")
        self.assertFalse(self.store.calls)

    def test_product(self):
        self.assertEqual(self.ask("FT18 current base gap?")["action"], "review")

    def test_abstain(self):
        self.assertEqual(self.ask("Base polymer grade revision B?")["action"], "abstain")

    def test_conflict(self):
        self.store.docs.append(self.store.docs[2])
        self.assertEqual(self.ask("Current base gap?")["action"], "review")

    def test_finish(self):
        self.assertIn("Unchanged", self.ask("Base finish A to B")["answer"])

    def test_variant(self):
        result = self.ask("Compare latest sport and base gaps.")
        self.assertEqual([p["requirement_id"] for p in result["evidence"]],
                         ["FT17-base-B-01", "FT17-sport-B-01"])
        self.assertNotIn("change", result["answer"])

    def test_route(self):
        with TestClient(create_app(lambda: self.store)) as client:
            self.assertEqual(client.get("/health").status_code, 200)
            self.assertEqual(client.post("/ask", json={"question":" "}).status_code, 422)
            data = client.post("/ask", json={"question":"Current base gap?"}).json()
            self.assertIn("4.0 mm", data["answer"])
            self.assertEqual(data["evidence"][0]["line"], 3)
        self.assertTrue(self.store.closed)


class LocalIntegration(TestCase):
    def test_live_ft17(self):
        import os
        if os.getenv("FT17_LIVE") != "1":
            self.skipTest("Set FT17_LIVE=1 with cached BGE and the existing FT17 database.")
        with TestClient(create_app()) as client:
            for question, expected in [
                ("Base clearance from revision A to revision B", "+1.0 mm"),
                ("Current base nominal gap?", "FT17-base-B-01"),
                ("Latest sport finish?", "satin grey"),
                ("Base polymer grade revision B?", "No matching evidence"),
            ]:
                with self.subTest(question=question):
                    response = client.post("/ask", json={"question": question})
                    self.assertEqual(response.status_code, 200)
                    self.assertIn(expected, response.json()["answer"])


class ComparisonTests(TestCase):
    def test_forward_api(self):
        with TestClient(create_app(FixtureStore)) as client:
            data = client.post("/ask", json={"question": "Compare base gap from revision A to revision B."}).json()
            c = data["comparison"]
            self.assertEqual(c["delta"], "+1.0")
            self.assertEqual(c["tolerance_change"], "unchanged")
            self.assertEqual([r["requirement_id"] for r in c["items"]],
                             ["FT17-base-A-01", "FT17-base-B-01"])

    def test_negative_delta(self):
        data = Assistant(FixtureStore()).ask("Base gap B to A")
        self.assertEqual(data["comparison"]["delta"], "-1.0")

    def test_variant_has_no_historical_change(self):
        data = Assistant(FixtureStore()).ask("Current sport and base gaps")
        self.assertIsNone(data["comparison"]["delta"])

    def test_missing_evidence_has_no_comparison(self):
        data = Assistant(FixtureStore()).ask("Base polymer grade A to B")
        self.assertIsNone(data["comparison"])
