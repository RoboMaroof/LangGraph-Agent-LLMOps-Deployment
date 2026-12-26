import json
from unittest import TestCase
from unittest.mock import Mock
from fastapi.testclient import TestClient

from engineering.api import create_app


class TraceTests(TestCase):
    def setUp(self):
        self.store = Mock()
        self.store.embed.return_value = [1.0]
        self.store.find.return_value = []
        client = TestClient(create_app(lambda: self.store))
        self.client = client.__enter__()
        self.addCleanup(client.__exit__, None, None, None)

    def post(self, question, status):
        with self.assertLogs("uvicorn.error.ft17", level="INFO") as logs:
            response = self.client.post("/ask", json={"question": question})
        self.assertEqual(len(logs.records), 1)
        raw = logs.records[0].getMessage()
        self.assertNotIn("PRIVATE", raw)
        event = json.loads(raw)
        self.assertEqual(response.status_code, status)
        self.assertEqual(event["status"], status)
        self.assertEqual(response.headers["x-trace-id"], event["trace_id"])
        self.assertGreaterEqual(event["api_ms"], 0)
        if status == 200:
            self.assertEqual(response.json()["trace_id"], event["trace_id"])
            self.assertEqual(response.json()["node_timings"], event["nodes"])
            self.assertGreaterEqual(event["lock_wait_ms"], 0)
            self.assertTrue(all(n["ms"] >= 0 for n in event["nodes"]))
        return event

    def test_two_searches_then_clarification(self):
        a = self.post("PRIVATE base gap A to B", 200)
        b = self.post("PRIVATE current gap?", 200)
        self.assertNotEqual(a["trace_id"], b["trace_id"])
        self.assertEqual([n["node"] for n in a["nodes"]],
                         ["interpret", "embed", "retrieve", "retrieve", "resolve"])
        self.assertEqual([n["node"] for n in b["nodes"]], ["interpret", "resolve"])
        self.assertEqual((a["searches"], b["searches"]), (2, 0))

    def test_rejected(self):
        self.assertNotIn("nodes", self.post("PRIVATE"*100, 422))
        self.store.embed.assert_not_called()

    def test_failed_and_recovered(self):
        self.store.embed.side_effect = RuntimeError("PRIVATE")
        self.assertNotIn("action", self.post("Current base gap?", 500))
        self.store.embed.side_effect = None
        self.assertEqual(self.post("Current base gap?", 200)["action"], "abstain")

    def test_health_unaffected(self):
        self.assertNotIn("x-trace-id", self.client.get("/health").headers)
