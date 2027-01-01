"""Audit a saved trim-v2 run and optionally rerank its frozen top 20 on CPU."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import mean, median
from time import perf_counter

from evaluation.trim_retrieval import MODEL, load, measure

RANKER = "cross-encoder/ms-marco-MiniLM-L6-v2"


def validate(data):
    docs, cases = load()
    texts = {d.requirement_id: d.embedding_text() for d in docs}
    raw = json.dumps([list(texts), list(texts.values()), cases], sort_keys=True)
    if data["dataset_sha256"] != hashlib.sha256(raw.encode()).hexdigest() or data["model"] != MODEL:
        raise ValueError("Baseline and installed benchmark differ")
    for c, row in zip(cases, data["rows"], strict=True):
        ids, scores = row["candidates"], row["scores"]
        if (any(c[k] != row[k] for k in c) or len(ids) != 20 or len(set(ids)) != 20
                or not set(ids) <= texts.keys() or len(scores) != 20
                or not all(map(math.isfinite, scores)) or scores != sorted(scores, reverse=True)):
            raise ValueError("Invalid record " + c["id"])
    return texts


def metrics(ids, gold):
    if not gold:
        return {}
    ranks = [ids.index(x)+1 if x in ids else 21 for x in gold]
    return dict(**measure(ids, gold), complete3=int(max(ranks) <= 3),
                **({"hit1_single": int(ranks[0] == 1)} if len(gold) == 1 else {}))


def rerank(row, texts, predict):
    ids = row["candidates"]
    scores = list(map(float, predict([(row["question"], texts[x]) for x in ids])))
    if len(scores) != len(ids) or not all(map(math.isfinite, scores)):
        raise ValueError("Bad model scores")
    order = sorted(range(len(ids)), key=lambda i: -scores[i])
    return [ids[i] for i in order], [scores[i] for i in order]


def summarize(rows, key):
    return {k: round(mean(r[key][k] for r in rows if k in r[key]), 5)
            for k in ("hit1_single", "complete3", "complete5", "rr5", "recall5", "recall20")}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline", type=Path)
    p.add_argument("--out", type=Path, help="Run reranking and save a new report")
    p.add_argument("--download", action="store_true")
    args = p.parse_args()
    if args.out and args.out.exists():
        p.error("Choose a new report filename")
    data = json.loads(args.baseline.read_text(encoding="utf8"))
    texts = validate(data)
    rows = data["rows"]
    for r in rows:
        r["before"] = metrics(r["candidates"], r["evidence"])
        if r["before"] and (not r["before"]["complete3"] or r["before"]["rr5"] < 1):
            print(r["id"], "top 3", r["candidates"][:3], "required", r["evidence"])
    before = summarize(rows, "before")
    print("BGE", before)
    if not args.out:
        return
    from sentence_transformers import CrossEncoder
    model = CrossEncoder(RANKER, device="cpu", local_files_only=not args.download)

    def predict(pairs):
        return model.predict(pairs, batch_size=20, show_progress_bar=False)

    rerank(rows[0], texts, predict)  # Warm up before timing.
    for r in rows:
        start = perf_counter()
        ids, scores = rerank(r, texts, predict)
        r["rerank_ms"] = (perf_counter() - start) * 1000
        r["reranked"], r["reranked_scores"] = ids, scores
        r["after"] = metrics(ids, r["evidence"])
        keys = ("complete3", "complete5", "rr5")
        if any(r["before"].get(k) != r["after"].get(k) for k in keys):
            print(r["id"], "required ranks before -> after",
                  *[[seq.index(x)+1 if x in seq else ">20" for x in r["evidence"]]
                    for seq in (r["candidates"], ids)])
    after = summarize(rows, "after")
    ms = round(median(r["rerank_ms"] for r in rows), 2)
    print("Reranked", after, "median added CPU ms", ms)
    report = dict(dataset_sha256=data["dataset_sha256"], model=MODEL, reranker=RANKER,
                  before=before, after=after, median_rerank_ms=ms, rows=rows)
    with args.out.open("x", encoding="utf8") as f:
        json.dump(report, f, indent=2, allow_nan=False)


if __name__ == "__main__":
    main()
