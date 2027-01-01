from dataclasses import asdict
from unittest import TestCase

from fastapi.testclient import TestClient
from engineering.api import create_app
from evaluation.ft17_benchmark import CASES, assess, run, stats
from ingestion.local_specs import load_specs


class Fixture:
    def __init__(self):
        self.docs = [asdict(d) for d in load_specs()]

    def embed(self, question):
        return [1.0]

    def find(self, vector, variant, period):
        key = "status" if period == "current" else "revision"
        return [d for d in self.docs if d["variant"] == variant and d[key] == period]

    def close(self):
        pass


class BenchmarkTests(TestCase):
    def test_nearest_rank(self):
        self.assertEqual(stats(range(1, 101)), dict(n=100, p50=50, p95=95, p99=99))
        self.assertNotIn("p99", stats(range(99)))
        self.assertEqual(stats([]), {"n": 0})

    def test_all_routes(self):
        with TestClient(create_app(Fixture)) as client:
            report = run(client, 2)
        self.assertEqual(report["warmup"]["passed"], 10)
        self.assertEqual(report["overall"]["passed"], 20)
        self.assertEqual(report["overall"]["nodes_and_graph_ms"]["embed"]["n"], 14)
        self.assertEqual(len(report["samples"]), 20)

    def test_semantic_regression(self):
        with TestClient(create_app(Fixture)) as client:
            body = client.post("/ask", json={"question": CASES["forward"][0]}).json()
        body["answer"] += " Unchanged."
        body["comparison"]["delta"] = "-1.0"
        body["evidence"].pop()
        errors, times = assess("forward", body, "wrong")
        self.assertEqual(set(errors), {"exact_answer", "comparison", "evidence", "trace"})
        self.assertAlmostEqual(times["retrieve"], sum(n["ms"] for n in body["node_timings"]
                                                      if n["node"] == "retrieve"))
