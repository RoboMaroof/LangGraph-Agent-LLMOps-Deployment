from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest import TestCase
from unittest.mock import Mock

from fastapi.testclient import TestClient
from engineering.api import create_app


class BypassTests(TestCase):
    def test_default(self):
        with TestClient(create_app(Mock)) as client:
            data = client.post("/ask", json={"question": "Current gap?"}).json()
            self.assertFalse(data["lock_bypassed"])

    def test_review(self):
        store = Mock()
        with TestClient(create_app(lambda: store, bypass_no_search=True)) as client:
            data = client.post("/ask", json={"question": "FT18 current base gap?"}).json()
            self.assertEqual(data["action"], "review")
            self.assertTrue(data["lock_bypassed"])
            self.assertEqual(data["graph_searches"], 0)
            store.embed.assert_not_called()
            store.find.assert_not_called()

    def test_clarifies_while_search_is_blocked(self):
        entered, release = Event(), Event()
        store = Mock()

        def slow_embed(question):
            entered.set()
            if not release.wait(10):
                raise TimeoutError()
            return [1.0]

        store.embed.side_effect = slow_embed
        store.find.return_value = []
        with TestClient(create_app(lambda: store, bypass_no_search=True)) as client:
            def ask(q):
                return client.post("/ask", json={"question": q}).json()

            with ThreadPoolExecutor(2) as pool:
                slow = pool.submit(ask, "Current base gap?")
                try:
                    self.assertTrue(entered.wait(3))
                    fast = pool.submit(ask, "Current gap?").result(timeout=3)
                    self.assertEqual(fast["action"], "clarify")
                    self.assertTrue(fast["lock_bypassed"])
                    self.assertEqual(fast["lock_wait_ms"], 0)
                    self.assertFalse(slow.done())
                finally:
                    release.set()
                result = slow.result(timeout=3)
                self.assertFalse(result["lock_bypassed"])
                self.assertEqual(result["action"], "abstain")
                self.assertNotEqual(result["trace_id"], fast["trace_id"])
                store.embed.assert_called_once()
                store.find.assert_called_once()
