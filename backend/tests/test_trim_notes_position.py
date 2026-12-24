from unittest import TestCase
import json

import httpx

from evaluation.trim_notes_position import canonical, mapping, run


class PositionTests(TestCase):
    def simulate(self, value):
        def reply(request):
            return httpx.Response(200, json={"done": True, "response": json.dumps({"line": value})})
        with httpx.Client(base_url="http://localhost", transport=httpx.MockTransport(reply)) as c:
            return run(c, "gemma3:1b")

    def test_rotation(self):
        for n in (2, 3):
            order = mapping(n, "rotated")
            for i in range(1, n+1):
                self.assertNotEqual(i, canonical(i, order))
                self.assertEqual(canonical(order.index(i)+1, order), i)
            self.assertEqual(canonical(0, order), 0)
            self.assertIsNone(canonical(None, order))

    def test_position_only(self):
        data = self.simulate(1)
        self.assertEqual(data["paired"]["rotated"]["same_position"], 12)
        self.assertEqual(data["paired"]["rotated"]["same_source"], 0)
        self.assertEqual(data["paired"]["repeat"]["same_source"], 12)
        self.assertEqual(data["rows"]["rotated"][0]["line"], 2)

    def test_withhold_not_counted_as_selected(self):
        data = self.simulate(0)
        self.assertEqual(data["paired"]["rotated"]["both_withheld"], 12)
        self.assertEqual(data["paired"]["rotated"]["same_source"], 0)

    def test_invalid_not_counted_as_withheld(self):
        data = self.simulate(True)
        self.assertEqual(data["paired"]["rotated"]["valid_pairs"], 0)
        self.assertEqual(data["scores"]["repeat"]["invalid"], 12)
