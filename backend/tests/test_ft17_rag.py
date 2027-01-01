import unittest
from unittest.mock import Mock, patch
from dataclasses import dataclass

from app.ft17_rag import LocalRAG, review


@dataclass
class Reply:
    text: str


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.db, self.enc, self.provider = Mock(), Mock(), Mock()
        self.db.count.return_value.count = 6
        self.enc.encode.return_value = [[1.0]]
        self.rag = LocalRAG(self.db, self.enc, self.provider)
        self.provider.generate.return_value = Reply("4 mm [FT17-base-B-01]")
        patcher = patch("app.ft17_rag.search", return_value=[("FT17-base-B-01", 0.71)])
        self.search = patcher.start()
        self.addCleanup(patcher.stop)

    def test_missing_index(self):
        self.db.collection_exists.return_value = False
        with self.assertRaises(RuntimeError):
            LocalRAG(self.db, self.enc, self.provider)

    def test_only_retrieved_passage_in_prompt(self):
        row = self.rag.ask("Current base gap?")
        prompt = self.provider.generate.call_args.args[0]
        self.assertIn("4.0 mm", prompt)
        self.assertNotIn("FT17-base-A", prompt)
        self.assertEqual(row["sources"][0]["line"], 3)
        self.assertTrue(self.search.call_args.args[3])
        self.enc.encode.assert_called_once_with(["Current base gap?"], queries=True)

    def test_keep_revisions(self):
        self.rag.ask("Compare A to B")
        self.assertFalse(self.search.call_args.args[3])

    def test_unknown_citation(self):
        self.provider.generate.return_value = Reply("[FT17-base-A-01]")
        row = self.rag.ask("Current base gap?")
        self.assertEqual(row["unknown_citations"], ["FT17-base-A-01"])

    def test_no_hits(self):
        self.search.return_value = []
        row = self.rag.ask("Material?")
        self.provider.generate.assert_not_called()
        self.assertTrue(review(row, dict(action="abstain", evidence=[]))["exact_abstention"])

    def test_retrieved_but_uncited(self):
        self.provider.generate.return_value = Reply("4 mm")
        checks = review(self.rag.ask("Base gap?"), dict(action="answer", evidence=["FT17-base-B-01"]))
        self.assertTrue(checks["all_evidence_retrieved"])
        self.assertFalse(checks["all_required_ids_cited"])
