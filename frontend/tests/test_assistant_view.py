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
