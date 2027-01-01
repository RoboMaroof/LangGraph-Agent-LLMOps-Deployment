"""FT17 development comparison. Exhaustive cosine search, no database."""
import argparse
import json
from pathlib import Path
from statistics import mean

from ingestion.local_specs import DEFAULT_DOCS, load_specs
from providers.local_embeddings import LocalEmbeddings, MODEL


def metrics(ranked, evidence, k=2):
    relevant = set(evidence)
    if not relevant or k < 1:
        raise ValueError("Need relevant IDs and positive k")
    hits = [i for i, rid in enumerate(ranked[:k], 1) if rid in relevant]
    return len(set(ranked[:k]) & relevant) / len(relevant), 1 / hits[0] if hits else 0.0


def compare(model):
    docs = load_specs()
    cases = json.loads((DEFAULT_DOCS.parent / "cases.json").read_text(encoding="utf-8"))
    ids = [d.requirement_id for d in docs]
    queries = model.encode([c["question"] for c in cases], queries=True)
    output = {}
    for mode, texts in [("plain", [d.text for d in docs]),
                        ("context", [d.embedding_text() for d in docs])]:
        vectors = model.encode(texts)
        scores = queries @ vectors.T
        rows = []
        for case, values in zip(cases, scores):
            order = sorted(range(len(ids)), key=lambda i: (-float(values[i]), ids[i]))
            ranked = [ids[i] for i in order]
            row = dict(question=case["question"], action=case["action"],
                       evidence=case["evidence"], ranking=[
                           (ids[i], float(values[i])) for i in order])
            if case["action"] in ("answer", "compare"):
                if not set(case["evidence"]).issubset(ids):
                    raise ValueError("Unknown evidence ID")
                row["recall"], row["rr"] = metrics(ranked, case["evidence"])
            rows.append(row)
        scored = [r for r in rows if "recall" in r]
        output[mode] = dict(n=len(scored), recall_at_2=mean(r["recall"] for r in scored),
                            mrr_at_2=mean(r["rr"] for r in scored), rows=rows)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true", help="Allow public model download")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    result = compare(LocalEmbeddings(offline=not args.download))
    print(MODEL, "CPU | 384 dimensions | cosine similarity | ties by ID")
    for mode, data in result.items():
        print(f"\n{mode}: n={data['n']} Recall@2={data['recall_at_2']:.3f} MRR@2={data['mrr_at_2']:.3f}")
        for row in data["rows"]:
            top = ", ".join(f"{key} {score:.4f}" for key, score in row["ranking"][:2])
            print(row["question"], "->", top, "(unscored)" if "rr" not in row else "")
    if args.report:
        args.report.write_text(json.dumps(dict(model=MODEL, results=result), indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
