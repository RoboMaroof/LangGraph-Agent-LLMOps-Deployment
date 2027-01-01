import unittest
import numpy as np
from evaluation.trim_frozen.__main__ import fixture, score
from evaluation.trim_frozen.parser import revised, expanded
from evaluation.trim_frozen.retrieval import run


class Toy:
    def encode(self, values, queries=False):
        return np.zeros((len(values),3))


def predict(batch):
    return list(range(len(batch)))


class FrozenTests(unittest.TestCase):
    def setUp(self):
        self.docs,self.texts,self.rows=fixture()
        self.results=run(self.docs,self.texts,self.rows,Toy(),predict)

    def test_frozen_failure_in_denominator(self):
        m=score(self.results,self.docs,self.texts,self.rows)
        self.assertEqual(m["split_v3"]["parse_failures"],["H17-alternate"])
        self.assertIn("H17",m["split_v3"]["alternate_incomplete_top3"])
        self.assertEqual(m["split_v3"]["split_requests"],29)

    def test_synonyms_keep_scope(self):
        for r in self.rows:
            a,b=revised(r["explicit"],self.docs),expanded(r["explicit"],self.docs)
            self.assertEqual(a[0],b[0])
        self.assertEqual(expanded(self.rows[18]["alternate"],self.docs)[1],
                         ["centre","polymer grade","retaining clips"])

    def test_missing_phrasing(self):
        del self.results["scope_bge"]["H01"]["alternate"]
        with self.assertRaises(ValueError):
            score(self.results,self.docs,self.texts,self.rows)

    def test_duplicate(self):
        ids=self.results["dense6"]["H01"]["explicit"]["ranked"]
        ids[1]=ids[0]
        with self.assertRaises(ValueError):
            score(self.results,self.docs,self.texts,self.rows)

    def test_pair_needs_both(self):
        for style in ("explicit","alternate"):
            self.results["dense6"]["H01"][style]["ranked"]=list(self.texts)[:6]
        m=score(self.results,self.docs,self.texts,self.rows)["dense6"]["complete3"]
        self.assertEqual(m["both"],m["explicit"]-len(m["lost"]))
        self.assertEqual(m["both"],m["alternate"]-len(m["gained"]))
