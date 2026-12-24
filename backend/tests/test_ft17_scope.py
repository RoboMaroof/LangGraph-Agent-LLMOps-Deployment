from unittest import TestCase
from app.ft17_scope import scope, lexical_field, plans, Intent


class ScopeTests(TestCase):
    def test_reverse(self):
        self.assertEqual(scope("Sport from revision B to revision A"), ("sport", "B_to_A"))

    def test_missing_variant(self):
        self.assertEqual(scope("Latest gap?"), ("unspecified", "current"))

    def test_two_variants(self):
        self.assertEqual(scope("Compare base and sport release B"), ("both", "B"))

    def test_conflicting_scope(self):
        self.assertEqual(scope("Current base revision A gap?")[1], "unspecified")

    def test_multiple_fields(self):
        self.assertEqual(lexical_field("Base finish and gap"), "unknown")

    def test_model_field_retained(self):
        p = Intent(field="gap", variant="both", period="B_to_A")
        result = plans("Sport finish revision B", p)
        self.assertEqual(result["variant_period"].field, "gap")
        self.assertEqual(result["lexical_control"].field, "finish")
        self.assertEqual(result["model"], p)
