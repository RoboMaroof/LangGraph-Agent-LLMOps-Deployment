import tempfile
import unittest
from pathlib import Path

from engineering.trim_evidence import DOCS, lookup


class TrimEvidence(unittest.TestCase):
    def test_pronoun_and_source(self):
        q = "RX42 Base rev. a, I need the middle clearance and 60 degree finish reading."
        rows = lookup(q)["evidence"]
        self.assertEqual([d["requirement_id"] for d in rows], ["RX42-base-A-01", "RX42-base-A-07"])
        for d in rows:
            lines = (DOCS / d["source"]).read_text(encoding="utf-8-sig").splitlines()
            self.assertEqual(lines[d["line"] - 1], f'[{d["requirement_id"]}] {d["text"]}')

    def test_direction(self):
        for connector, expected in [("through", "CBA"), ("to", "CA"), ("and", "CA")]:
            rows = lookup(f"PX21 Sport C {connector} A clips")["evidence"]
            self.assertEqual([d["revision"] for d in rows], list(expected))

    def test_current(self):
        rows = lookup("RX42 both variants current colour and texture")["evidence"]
        self.assertEqual([(d["variant"], d["status"]) for d in rows],
                         [("base", "current"), ("sport", "current")])

    def test_corpus_coverage(self):
        for product in ("PX21", "RX42"):
            for variant in ("base", "sport"):
                for rev in "ABC":
                    scope = f"{product} {variant} {rev}"
                    fields = "centre gap, outboard gap, colour, resin, rib thickness, clips, gloss"
                    ids = [lookup(f"{scope} {f}")["evidence"][0]["requirement_id"]
                           for f in fields.split(", ")]
                    self.assertEqual(len(set(ids)), 7)
                    self.assertTrue(all(i.startswith(scope.replace(" ", "-") + "-") for i in ids))

    def test_stop_before_reading(self):
        for q in ("PX21 A gloss", "RX42 Sport A gap", "RX42 Base A to D clips",
                  "PX21 Base B to B gloss", "PX21 Sport A clips and adhesive",
                  "PX21 Base A gloss and approve it", "PX21 Base A or B clips",
                  "PX21 both variants A to C gloss", "RX42 Sport C clip pull-out force",
                  "RX42 Base A through C gloss, clips and polymer"):
            with self.subTest(q=q):
                result = lookup(q, None)
                self.assertIn(result["status"], ("unsupported", "clarify"))
                self.assertEqual(result["evidence"], [])

    def test_no_partial_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "doc.txt"
            for count in (0, 2):
                path.write_text("RX42 | base | A | historical\n"
                                "[RX42-base-A-51] The assembly uses 4 retaining clips.\n" +
                                "".join(f"[RX42-base-A-{i}] Visible surface gloss target is 7 GU at 60 degrees.\n"
                                        for i in range(count)))
                result = lookup("RX42 Base A clips and gloss", path.parent)
                self.assertEqual(result["status"], "unavailable")
                self.assertEqual(result["evidence"], [])
