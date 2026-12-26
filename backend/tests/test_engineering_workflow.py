import os
from contextlib import closing
from dataclasses import asdict
from unittest import TestCase, skipUnless

from engineering.service import Assistant
from engineering.workflow import GraphAssistant
from ingestion.local_specs import load_specs


class Fixture:
    def __init__(self):
        self.docs = [asdict(d) for d in load_specs()]
        self.embeds = 0
        self.calls = []

    def embed(self, question):
        self.embeds += 1
        return [1.0]

    def find(self, vector, variant, period):
        self.calls.append((variant, period))
        key = "status" if period == "current" else "revision"
        return [d for d in self.docs if d["variant"] == variant and d[key] == period]


class WorkflowTests(TestCase):
    def setUp(self):
        self.store = Fixture()
        self.ask = GraphAssistant(self.store).ask

    def test_no_search(self):
        for q, action in [("Current gap?", "clarify"), ("Sport finish?", "clarify"),
                          ("FT18 base gap revision A", "review"),
                          ("Sport and base gap A to B", "review")]:
            self.assertEqual(self.ask(q)["steps"], ["interpret", "resolve", action])
        self.assertEqual((self.store.embeds, self.store.calls), (0, []))

    def test_reverse(self):
        r = self.ask("Base gap B to A")
        self.assertEqual(r["comparison"]["delta"], "-1.0")
        self.assertEqual(self.store.calls, [("base", "B"), ("base", "A")])
        self.assertEqual(self.store.embeds, 1)

    def test_parity_and_reuse(self):
        for q in ["Base gap A to B", "Current sport finish?", "Current base and sport gaps",
                  "Current gap?", "Base polymer grade revision B", "FT18 current gap"]:
            with self.subTest(q=q):
                old = Assistant(Fixture()).ask(q)
                new = self.ask(q)
                for key in old.keys() - {"elapsed_ms"}:
                    self.assertEqual(old[key], new[key])

    def test_missing_side(self):
        self.store.docs = [d for d in self.store.docs if d["revision"] == "A"]
        r = self.ask("Base gap A to B")
        self.assertEqual(r["action"], "abstain")
        self.assertIsNone(r["comparison"])

    def test_conflict(self):
        self.store.docs *= 2
        self.assertEqual(self.ask("Current base gap")["action"], "review")

    @skipUnless(os.getenv("FT17_LIVE") == "1", "Needs BGE cache and FT17 index")
    def test_live(self):
        from engineering.store import LocalStore
        with closing(LocalStore()) as store:
            assistant = GraphAssistant(store)
            r = assistant.ask("Base gap A to B")
            self.assertEqual(r["comparison"]["delta"], "+1.0")
            self.assertEqual([d["requirement_id"] for d in r["evidence"]],
                             ["FT17-base-A-01", "FT17-base-B-01"])
            self.assertEqual(assistant.ask("Current gap?")["graph_searches"], 0)
