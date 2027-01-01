import json
from unittest import TestCase
import httpx
from evaluation.trim_notes_qwen import evaluate, stability, MODEL, protocol


class QwenTests(TestCase):
    def test_protocol(self):
        for mode in ("schema", "examples_schema"):
            sent = []
            def handler(request):
                sent.append(json.loads(request.content))
                return httpx.Response(200, json={"done": True, "response": '{"line":1}'})
            with httpx.Client(base_url="http://localhost", transport=httpx.MockTransport(handler)) as c:
                r = evaluate(c, mode)
            self.assertEqual(len(sent), 36)
            self.assertTrue(all(x["model"] == MODEL for x in sent))
            self.assertTrue(all(("Worked examples" in x["prompt"]) == (mode == "examples_schema")
                                for x in sent))
            self.assertEqual(r["stability"]["correct_both_orders"], 0)
            self.assertEqual(r["paired"]["rotated"]["same_position"], 12)
            self.assertNotIn(MODEL, protocol.MODES)

    def test_valid_and_invalid(self):
        def arm(predictions):
            return [dict(case=i, expected=g, line=p) for i, (g, p) in
                    enumerate(zip([2, 0, 0], predictions, strict=True))]
        data = dict(original=arm([2,0,0]), rotated=arm([2,0,None]), repeat=arm([0,0,0]))
        s = stability(data)
        self.assertEqual((s["correct_both_orders"], s["withheld_both_orders"],
                          s["invalid_pairs"], s["repeat_changes"]), (1,1,1,1))
        data["repeat"].reverse()
        with self.assertRaises(ValueError):
            stability(data)
