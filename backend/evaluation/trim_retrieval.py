"""Exact cosine retrieval with frozen candidates for later reranking."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import mean

import numpy as np
from ingestion.local_specs import load_specs
from providers.local_embeddings import LocalEmbeddings, MODEL

ROOT = Path(__file__).resolve().parents[2] / "examples" / "trim_v2"


def load():
    docs = load_specs(ROOT / "docs")
    cases = json.loads((ROOT / "evaluation.json").read_text(encoding="utf-8"))
    ids = {d.requirement_id for d in docs}
    if len({c["id"] for c in cases}) != len(cases):
        raise ValueError("Duplicate query ID")
    for c in cases:
        labels = set(c["evidence"])
        if (not labels <= ids or len(labels) != len(c["evidence"]) or
                c["action"] not in {"retrieve", "abstain"} or
                bool(labels) != (c["action"] == "retrieve")):
            raise ValueError(c["id"])
    return docs, cases


def measure(ranked, labels):
    gold = set(labels)
    if not gold:
        return {}
    top = ranked[:5]
    return dict(recall5=len(gold.intersection(top))/len(gold),
                rr5=next((1/i for i, rid in enumerate(top, 1) if rid in gold), 0.0),
                complete5=int(gold.issubset(top)),
                recall20=len(gold.intersection(ranked[:20]))/len(gold))


def run(encoder):
    docs, cases = load()
    ids = [d.requirement_id for d in docs]
    questions = [c["question"] for c in cases]
    passages = [d.embedding_text() for d in docs]
    vectors = encoder.encode(passages)
    scores = encoder.encode(questions, queries=True) @ vectors.T
    if scores.shape != (len(cases), len(docs)) or not np.isfinite(scores).all():
        raise ValueError("Invalid score matrix")
    rows = []
    for c, values in zip(cases, scores, strict=True):
        order = sorted(range(len(ids)), key=lambda i: (-float(values[i]), ids[i]))[:20]
        ranked = [ids[i] for i in order]
        rows.append(dict(**c, candidates=ranked, scores=[float(values[i]) for i in order],
                         metrics=measure(ranked, c["evidence"])))
    scored = [r["metrics"] for r in rows if r["metrics"]]
    summary = {k: mean(r[k] for r in scored) for k in scored[0]}
    digest = hashlib.sha256(json.dumps([ids, passages, cases], sort_keys=True).encode()).hexdigest()
    return dict(dataset_sha256=digest, model=MODEL, scored=len(scored), summary=summary, rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out and args.out.exists():
        parser.error("Report exists. Choose a new filename or omit --out.")
    result = run(LocalEmbeddings(offline=True))
    print("Scored:", result["scored"], result["summary"])
    for row in result["rows"]:
        if row["metrics"].get("complete5") == 0:
            print(row["id"], "missing at 5:", sorted(set(row["evidence"])-set(row["candidates"][:5])))
    if args.out:
        with args.out.open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
