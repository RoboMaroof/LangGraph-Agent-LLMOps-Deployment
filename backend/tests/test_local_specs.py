import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from ingestion.local_specs import load_specs

HEADER = "FT17 | base | A | historical\n"
ROW = "[FT17-base-A-01] Gap is 3.0 mm.\n"


class LocalSpecTests(unittest.TestCase):
    def test_fixture_and_order(self):
        rows = load_specs()
        self.assertEqual([r.requirement_id for r in rows],
                         [f"FT17-{tag}-{i:02d}" for tag in ("base-A", "base-B", "sport-B")
                          for i in (1, 2)])
        self.assertEqual(rows, load_specs())

    def test_source_and_context(self):
        item = load_specs()[2]
        self.assertEqual((item.source, item.line), ("FT17-base-B.txt", 3))
        self.assertIn("FT17 base revision B (current)", item.embedding_text())
        self.assertIn("4.0 mm", item.text)
        self.assertNotIn("5.0 mm", item.text)

    def test_labels_stay_out(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.txt").write_text(HEADER + ROW)
            (root / "answers.json").write_text("invalid input")
            self.assertEqual(len(load_specs(root)), 1)

    def test_duplicate_across_sources(self):
        with TemporaryDirectory() as tmp:
            for name in ("a.txt", "b.txt"):
                (Path(tmp) / name).write_text(HEADER + ROW)
            with self.assertRaisesRegex(ValueError, "duplicate ID"):
                load_specs(Path(tmp))

    def test_bad_inputs(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaisesRegex(ValueError, "No .txt"):
                load_specs(root)
            for content in ("", HEADER, HEADER + "broken", HEADER + ROW.replace("base", "sport")):
                with self.subTest(content=content):
                    (root / "a.txt").write_text(content)
                    with self.assertRaises(ValueError):
                        load_specs(root)
