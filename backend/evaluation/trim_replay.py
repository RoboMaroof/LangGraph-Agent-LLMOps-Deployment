"""Replay MiniLM ordering within the original BGE top five. No model calls."""
import argparse
import json
import math
from pathlib import Path

from evaluation.trim_rerank import RANKER, metrics, summarize, validate


def restrict(ids, ranked):
    if len(ids) != len(ranked) or len(set(ids)) != len(ids) or set(ids) != set(ranked):
        raise ValueError("Expected a permutation of the original candidates")
    keep = set(ids[:5])
    return [x for x in ranked if x in keep] + ids[5:]


def replay(data):
    validate(data)
    if data["reranker"] != RANKER:
        raise ValueError("Unexpected reranker")
    rows = []
    for r in data["rows"]:
        b, full, scores = r["candidates"], r["reranked"], r["reranked_scores"]
        if len(scores) != len(b) or not all(map(math.isfinite, scores)) or scores != sorted(scores, reverse=True):
            raise ValueError("Invalid scores for " + r["id"])
        limited = restrict(b, full)
        orders = dict(bge=b, mini20=full, mini5=limited)
        gold = r["evidence"]
        rows.append(dict(id=r["id"], evidence=gold, orders=orders,
                         **{k: metrics(v, gold) for k, v in orders.items()}))
    return dict(dataset_sha256=data["dataset_sha256"], reranker=RANKER,
                summary={k: summarize(rows, k) for k in ("bge", "mini20", "mini5")}, rows=rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("report", type=Path)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    result = replay(json.loads(args.report.read_text(encoding="utf8")))
    for name, stats in result["summary"].items():
        print(name, stats)
    for r in result["rows"]:
        if not r["evidence"]:
            continue
        if any(r[k]["complete3"] == 0 for k in r["orders"]):
            print(r["id"], "required ranks", {k: [v.index(x)+1 if x in v else ">20"
                  for x in r["evidence"]] for k, v in r["orders"].items()})
        if r["bge"]["complete5"] > r["mini20"]["complete5"]:
            print(r["id"], "required", r["evidence"], "MiniLM first six", r["orders"]["mini20"][:6])
    if args.out:
        with args.out.open("x", encoding="utf8") as f:
            json.dump(result, f, indent=2)


if __name__ == "__main__":
    main()
