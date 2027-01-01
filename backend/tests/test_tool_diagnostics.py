import json
import unittest

import httpx

from evaluation import tool_diagnostics as d
from evaluation import tool_plans as v1


class Diagnostics(unittest.TestCase):
    def test_contract(self):
        self.assertEqual(d.request("q", "m", "full"), v1.payload("q", "m"))
        small = d.request("q", "m", "action_only")
        self.assertEqual(small["format"]["required"], ["action"])
        self.assertEqual(json.loads(small["prompt"]), {"request": "q"})
        self.assertEqual(len(v1.SCHEMA["required"]), 5)

    def test_validation(self):
        for obj, reason in [(v1.plan("ask", "PX21"), "unexpected_arguments"),
                            (v1.plan("compare"), "missing_arguments"),
                            (v1.plan("compare", "RX42", "sport", "A", "A"), "same_revision"),
                            (v1.plan("delete"), "enum_or_type"),
                            ({"action": "review"}, "keys"), (v1.plan("clarify"), None)]:
            body = dict(done=True, response=json.dumps(obj))
            self.assertEqual(d.classify(body, "full"), (obj, reason))

    def test_generation_errors(self):
        for raw, reason in [("{", "malformed_json"), ('{"a":1,"a":2}', "duplicate_key")]:
            self.assertEqual(d.classify(dict(done=True, response=raw), "full")[1], reason)
        self.assertEqual(d.classify(dict(done=True, done_reason="length"), "full")[1], "length")

    def test_pairs(self):
        order = []

        def handler(req):
            self.assertEqual(req.url.path, "/api/generate")
            full = len(json.loads(req.content)["format"]["required"]) == 5
            order.append(full)
            obj = v1.plan("clarify", "PX21") if full else {"action": "ask"}
            return httpx.Response(200, json=dict(done=True, response=json.dumps(obj)))

        with httpx.Client(transport=httpx.MockTransport(handler), base_url="http://test") as c:
            rows = d.run(c, "test", [("q", v1.plan("clarify"))] * 2)
        self.assertEqual(order, [True, False, False, True])
        score = d.score(rows, "full")
        self.assertEqual(score["matching_action_in_rejected"], 2)
        self.assertEqual(score["route_correct"], 0)
        self.assertIn("PX21", rows[0]["full"]["raw"])
        self.assertEqual(d.score(rows, "action_only")["unnecessary_calls"], 2)

    def test_transport(self):
        with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(503)),
                          base_url="http://test") as c:
            rows = d.run(c, "test", [("q", v1.plan("clarify"))])
        self.assertEqual(d.score(rows, "full")["errors"], {"http": 1})
