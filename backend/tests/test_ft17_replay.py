import unittest
from unittest.mock import Mock
from app.ft17_replay import grade, replay


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.sources = [dict(requirement_id="R1", text="fixture fact", variant="base",
                             revision="B", status="current")]
        self.case = dict(question="Gap?", action="answer", expected="SECRET LABEL", evidence=["R1"])
        self.report = dict(rows=[dict(question="Gap?", sources=self.sources,
                                      answer="PRIOR", generation=dict(model="gemma2:2b"))])

    def test_identical_evidence_no_leakage(self):
        provider = Mock()
        provider.generate.return_value.text = "fact [R1]"
        pairs = replay(self.report, [self.case], provider)
        self.assertEqual(provider.generate.call_count, 2)
        for call in provider.generate.call_args_list:
            self.assertIn("[R1] base revision B (current): fixture fact", call.args[0])
            self.assertNotIn("SECRET LABEL", call.args[0])
            self.assertNotIn("PRIOR", call.args[0])
        self.assertFalse(pairs[0]["saved"]["checks"]["all_required_ids_cited"])

    def test_unknown_id(self):
        row = grade("fact [R1] [X]", self.sources, self.case)
        self.assertEqual(row["unknown"], ["X"])
        self.assertEqual(row["checks"]["extra_citations"], ["X"])

    def test_incomplete_report(self):
        with self.assertRaises(ValueError):
            replay({"rows": []}, [self.case], Mock())

    def test_absence_is_separate(self):
        row = grade("NOT SPECIFIED", self.sources, dict(action="abstain", evidence=[]))
        self.assertEqual(row["checks"], {"exact_abstention": True})
