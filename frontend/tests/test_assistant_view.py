"""Run with Streamlit installed. These tests require no API or model."""
import sys
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

import requests
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


class AssistantView(TestCase):
    def setUp(self):
        imports = patch.object(sys, "path", [str(ROOT), *sys.path])
        imports.start()
        self.addCleanup(imports.stop)
        mock = patch("requests.post")
        self.post = mock.start()
        self.addCleanup(mock.stop)
        self.app = AppTest.from_file(str(ROOT / "engineering.py")).run()
        self.assertFalse(self.app.exception)

    def respond(self, action, result=None, status=200):
        data = dict(action=action, executed=result is not None, trace_id="test",
                    steps=["route", action] if result is not None else ["route"], elapsed_ms=1, reason="Check the request", result=result)
        self.post.return_value = Mock(status_code=status, **{"json.return_value": data})

    def test_example_and_clear(self):
        self.respond("ask", dict(action="answer", answer="Base gap 4 mm", evidence=[]))
        app = self.app
        app.button(key="run_Specification").click().run()
        self.assertTrue(any(t.value == "Base gap 4 mm" for t in app.text))
        self.assertEqual(len(app.get("download_button")), 1)
        for mode in ["Check specifications", "Review notes", "Compare revisions",
                     "Find evidence", "Assistant"]:
            app.radio[0].set_value(mode).run()
            self.assertFalse(app.exception)
        next(b for b in app.button if b.label == "Clear conversation").click().run()
        self.assertFalse(app.chat_message)
        self.post.assert_called_once()

    def test_review_outage(self):
        self.respond("review", dict(reason="inference_failed", sources=[
            dict(line=1, text="First"), dict(line=2, text="Second")]), 503)
        self.app.chat_input[0].set_value("Review notes:\nFirst\nSecond").run()
        self.assertIn("Human verification", self.app.warning[0].value)
        self.assertFalse(self.app.get("download_button"))

    def test_independent_turns(self):
        self.respond("clarify")
        for i in range(7):
            self.app.chat_input[0].set_value(f"Question {i}").run()
        self.assertEqual(len(self.app.chat_message), 12)
        self.assertEqual(self.post.call_count, 7)
        self.assertEqual(self.post.call_args.kwargs["json"], {"question": "Question 6"})

    def test_timeout(self):
        self.post.side_effect = requests.Timeout()
        self.app.chat_input[0].set_value("PX21 Sport A gloss").run()
        self.assertIn("timed out", self.app.error[0].value)
        self.post.assert_called_once()

    def test_inconsistent_stop(self):
        self.respond("unsupported", {"answer": "Should never display"})
        self.app.chat_input[0].set_value("Approve this").run()
        self.assertTrue(self.app.error)
        self.assertFalse(self.app.get("download_button"))

    def test_incomplete_notes(self):
        self.respond("clarify")
        self.app.chat_input[0].set_value("Review notes:\nOne statement").run()
        self.assertTrue(self.app.info)
        self.assertFalse(self.app.get("download_button"))

    def test_comparison_values_and_sources(self):
        def value(rev, amount, tolerance):
            return dict(requirement_id="RX42-base-" + rev + "-01", value=amount,
                        tolerance=tolerance, text="Cited clearance", source=rev + ".txt",
                        line=3, status="current" if rev == "C" else "historical")

        for before, after, delta in (("A", "C", "+1.0"), ("C", "A", "-1.0")):
            amounts = {"A": "2.5", "C": "3.5"}
            item = dict(property="Centre clearance", unit="mm", changed=True,
                        before=value(before, amounts[before], "0.4"),
                        after=value(after, amounts[after], "0.4"),
                        delta=delta, tolerance_changed=False)
            self.respond("compare", dict(action="compare", product="RX42", variant="base",
                                         before=before, after=after, items=[item]))
            self.app.chat_input[0].set_value(f"Compare RX42 Base {before} to {after}").run()
            self.assertFalse(self.app.exception or self.app.error)
            turn = self.app.chat_message[-1]
            table = next(x.value for x in turn.get("markdown") if "| Property" in x.value)
            self.assertIn(f"| Rev {before} | Rev {after} |", table)
            self.assertIn(f"| {amounts[before]} ± 0.4 mm | {amounts[after]} ± 0.4 mm | {delta} mm |", table)
            refs = [c.value.split()[0] for c in turn.get("caption") if "RX42-" in c.value]
            self.assertEqual(refs, [f"RX42-base-{r}-01" for r in (before, after)])

    def test_no_change_still_has_evidence(self):
        def row(rev):
            return dict(requirement_id=f"RX42-base-{rev}-03", value="grey",
                        tolerance=None, text="Colour: grey.", source=rev + ".txt",
                        line=5, status="historical")
        item = dict(property="Colour", unit=None, changed=False, before=row("A"),
                    after=row("B"), delta=None, tolerance_changed=False)
        self.respond("compare", dict(action="compare", product="RX42", variant="base",
                                     before="A", after="B", items=[item]))
        self.app.chat_input[0].set_value("Compare RX42 Base A to B").run()
        self.assertFalse(self.app.exception or self.app.error)
        self.assertTrue(any("| grey | grey | Unchanged |" in x.value for x in self.app.markdown))
        self.assertEqual(sum(x.value == "Colour: grey." for x in self.app.text), 2)
