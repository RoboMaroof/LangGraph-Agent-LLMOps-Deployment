"""Exercise the actual graph via HTTP with a small in-memory fixture."""
from dataclasses import asdict
from unittest import TestCase

from fastapi.testclient import TestClient

from engineering.api import create_app
from ingestion.local_specs import load_specs


class Store:
    def __init__(self):
        self.calls = []
        self.docs = [asdict(d) for d in load_specs()]
        self.closed = False

    def embed(self, question):
        self.calls.append("embed")
        return [1.0]

    def find(self, vector, variant, period):
        self.calls.append((variant, period))
        key = "status" if period == "current" else "revision"
        return [d for d in self.docs if d["variant"] == variant and d[key] == period]

    def close(self):
        self.closed = True


class GraphAPI(TestCase):
    def setUp(self):
        self.store = Store()
        client = TestClient(create_app(lambda: self.store))
        self.client = client.__enter__()
        self.addCleanup(client.__exit__, None, None, None)

    def ask(self, question):
        resp = self.client.post("/ask", json={"question": question})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["steps"][-1], data["action"])
        self.assertEqual(len(data["graph_retrieval"]), data["graph_searches"])
        return data

    def test_compare_then_clarify(self):
        r = self.ask("Base gap A to B")
        self.assertEqual(r["comparison"]["delta"], "+1.0")
        self.assertEqual(r["graph_searches"], 2)
        r = self.ask("Current gap?")
        self.assertEqual(r["steps"], ["interpret", "resolve", "clarify"])
        self.assertEqual(r["graph_retrieval"], [])
        self.assertEqual(r["evidence"], [])
        self.assertEqual(self.store.calls, ["embed", ("base", "A"), ("base", "B")])

    def test_abstain(self):
        r = self.ask("Base polymer grade revision B")
        self.assertEqual(r["action"], "abstain")
        self.assertEqual(len(r["graph_retrieval"][0]["candidates"]), 2)
        self.assertEqual(r["evidence"], [])

    def test_first_target_missing(self):
        self.store.docs = [d for d in self.store.docs if d["revision"] == "B"]
        r = self.ask("Base gap A to B")
        self.assertEqual(r["action"], "abstain")
        self.assertIsNone(r["comparison"])
        self.assertEqual(len(r["searches"]), 1)
        self.assertEqual(r["graph_searches"], 2)
        self.assertEqual(r["graph_retrieval"][0]["candidates"], [])
        self.assertIn("FT17-base-B-01", r["graph_retrieval"][1]["candidates"])

    def test_bad_request(self):
        for q in [" ", "x"*501]:
            self.assertEqual(self.client.post("/ask", json={"question": q}).status_code, 422)
        self.assertFalse(self.store.calls)
