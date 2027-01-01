from collections import Counter
from threading import Barrier, local
from unittest import TestCase
from uuid import uuid4
from evaluation.ft17_concurrency import CASES, measure, schedule


def fake(client, name):
    return dict(case=name, expected=CASES[name][1], trace=uuid4().hex,
                failures=[], client_ms=5, ms=dict(lock=1, graph=3))


class LoadTests(TestCase):
    def test_schedule(self):
        self.assertEqual(list(schedule(3)), list(schedule(3)))
        self.assertEqual(Counter(schedule(3)), {k: 3 for k in CASES})

    def test_overlap_and_warmup(self):
        gate = Barrier(4, timeout=5)
        state = local()

        def overlap(c, name):
            if not hasattr(state, "ready"):
                state.ready = True
                gate.wait()
            return fake(c, name)

        r = measure(None, 4, 2, overlap)
        self.assertEqual(r["warmup"]["passed"], 10)
        self.assertEqual(r["overall"]["passed"], 20)
        self.assertEqual(r["overall"]["nodes_and_graph_ms"]["lock"]["p95"], 1)

    def test_duplicate_trace(self):
        r = measure(None, 2, 1, lambda c, n: dict(fake(c, n), trace="duplicate"))
        self.assertEqual(r["overall"]["failures"], {"duplicate_trace": 10})
