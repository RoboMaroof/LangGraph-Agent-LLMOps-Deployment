"""No model, active daemon, credentials or network needed."""
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from app.local_api import app


class LocalAPITest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        mock = patch("providers.ollama_provider.httpx.post")
        self.post = mock.start()
        self.addCleanup(mock.stop)

    def reply(self, data, status=200):
        self.post.return_value = httpx.Response(
            status, json=data, request=httpx.Request("POST", "http://localhost/api/generate")
        )

    def test_liveness(self):
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})
        self.post.assert_not_called()

    def test_validation_before_generation(self):
        for payload in ({"prompt": " "}, {"prompt": "a" * 8001},
                        {"prompt": "x", "model": "other"}, {"prompt": "x", "base_url": "other"}):
            with self.subTest(payload_keys=list(payload)):
                self.assertEqual(self.client.post("/generate", json=payload).status_code, 422)
        self.post.assert_not_called()

    def test_metrics_and_default_model(self):
        self.reply(dict(done=True, response=" yes ", eval_count=49, prompt_eval_count=94,
                        eval_duration=500_000_000, load_duration=30_000_000))
        response = self.client.post("/generate", json={"prompt": "sample"})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["text"], "yes")
        self.assertEqual(data["tokens_per_second"], 98)
        self.assertAlmostEqual(data["load_duration_s"], 0.03)
        self.assertEqual(data["input_tokens"], 94)
        self.assertEqual(self.post.call_args.args[0], "http://127.0.0.1:11434/api/generate")
        self.assertEqual(self.post.call_args.kwargs["json"]["model"], "gemma2:2b")

    def test_second_model_optional_metrics(self):
        self.reply(dict(done=True, response="ok"))
        data = self.client.post("/generate", json={"prompt": "x", "model": "gemma3:1b"}).json()
        self.assertEqual(data["model"], "gemma3:1b")
        self.assertIsNone(data["tokens_per_second"])

    def test_invalid_or_failed_response(self):
        for status, body, expected in [(200, {"done": False}, 502), (200, [], 502),
                                       (404, {"error": "private"}, 503), (500, {}, 502)]:
            self.reply(body, status)
            result = self.client.post("/generate", json={"prompt": "x"})
            self.assertEqual(result.status_code, expected)
            self.assertNotIn("private", result.text)

    def test_transport_errors(self):
        for error, expected in [(httpx.ConnectError("offline"), 503),
                                (httpx.ReadTimeout("timeout"), 504)]:
            self.post.side_effect = error
            self.assertEqual(self.client.post("/generate", json={"prompt": "x"}).status_code, expected)
