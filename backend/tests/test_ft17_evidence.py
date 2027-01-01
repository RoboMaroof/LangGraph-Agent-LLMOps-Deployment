import unittest
from dataclasses import asdict
from app.ft17_evidence import decide
from ingestion.local_specs import load_specs


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.a, self.af, self.b, self.bf, self.s, self.sf = map(asdict, load_specs())

    def test_variant(self):
        action, answer = decide("Current base gap?", [self.s, self.b])
        self.assertEqual(action, "answer")
        self.assertNotIn("sport", answer)
        self.assertIn("4.0 mm", answer)

    def test_missing_property(self):
        self.assertEqual(decide("Polymer grade for base revision B?", [self.bf, self.af]),
                         ("abstain", "NOT SPECIFIED"))

    def test_new_property_evidence(self):
        new = dict(self.bf, text="The polymer grade shall be EX-7.", requirement_id="FT17-base-B-03")
        self.assertEqual(decide("Polymer grade for base revision B?", [new])[1],
                         "EX-7 [FT17-base-B-03]")

    def test_changed_values(self):
        new = dict(self.b, text=self.b["text"].replace("4.0", "2.2"))
        self.assertIn("-0.8 mm", decide("Base gap A to B?", [new, self.a])[1])

    def test_missing_side(self):
        self.assertEqual(decide("Base gap A to B?", [self.b])[0], "abstain")

    def test_ambiguous(self):
        self.assertEqual(decide("Current nominal gap?", [self.b, self.s])[0], "clarify")

    def test_conflict(self):
        self.assertEqual(decide("Current base gap?", [self.b, self.b])[0], "review")
