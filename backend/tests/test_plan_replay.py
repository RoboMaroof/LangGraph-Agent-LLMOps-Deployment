import json
import unittest

from evaluation import plan_replay as r


class ReplayTests(unittest.TestCase):
    def setUp(self):
        gold = dict(name="ask", arguments={})
        self.val = [dict(question="q", target=gold)]
        self.data = dict(status="pilot_completed", model=r.fmt.MODEL, revision=r.probe.REV,
                         manifest=r.fmt.MANIFEST)
        for phase, args in [("before", {}), ("after", {"properties": {}, "required": []})]:
            raw = "<tool_call>" + json.dumps(dict(name="ask", arguments=args)) + "</tool_call>"
            rows = [dict(id=1, question="q", gold=gold, prediction=r.pilot.parse(raw),
                         raw=raw, ended=True, exact=not args)]
            self.data[phase] = dict(rows=rows, scores=r.pilot.summary(rows))

    def test_schema_is_invalid(self):
        result = r.audit(self.data, self.val)
        self.assertEqual(result["lost"], [1])
        self.assertEqual(result["after"]["schema_in_arguments"], 1)
        self.assertEqual(result["after"]["raw_name_correct"], 1)
        self.assertEqual(result["after"]["valid"], 0)

    def test_stale_score(self):
        self.data["before"]["scores"]["exact"] = 0
        with self.assertRaises(ValueError):
            r.audit(self.data, self.val)

    def test_order(self):
        self.val[0]["question"] = "different"
        with self.assertRaises(ValueError):
            r.audit(self.data, self.val)

    def test_raw_drift(self):
        a = self.data["before"]["rows"]
        b = [dict(a[0], raw=a[0]["raw"] + " ")]
        self.assertEqual(r.differences(a, b), dict(raw=[1], ended=[], prediction=[]))

    def test_balanced(self):
        rows = [dict(target=dict(name=a), family=f"pattern-{i}")
                for a in r.pilot.TOOLS + r.pilot.STOPS for i in range(4)]
        self.assertEqual(r.subset(rows * 4), rows)
        with self.assertRaises(ValueError):
            r.subset(rows[:-1])
