"""FT17 pilot: compare unrestricted and explicit current-only local retrieval."""
import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import re
from statistics import mean
from uuid import uuid5, NAMESPACE_URL

from ingestion.compare_embeddings import metrics
from ingestion.local_specs import load_specs, DEFAULT_DOCS
from providers.local_embeddings import LocalEmbeddings, MODEL

STORE = Path.home() / ".local" / "share" / "ft17-pilot" / "qdrant"


def current_only(question):
    # Deliberately narrow rule for this fixture. Not a general intent classifier.
    return bool(re.search(r"\bcurrent\b", question, re.I))


def summary(rows):
    scored = [r for r in rows if r["action"] in ("answer", "compare")]
    values = [metrics(r["ids"], r["evidence"]) for r in scored]
    return dict(n=len(values), recall_at_2=mean(v[0] for v in values),
                mrr_at_2=mean(v[1] for v in values),
                complete=sum(v[0] == 1 for v in values))


def collection_name(docs):
    raw = json.dumps([MODEL, [asdict(d) for d in docs],
                      [d.embedding_text() for d in docs]], sort_keys=True)
    return "ft17_" + hashlib.sha256(raw.encode()).hexdigest()[:16]


def index(client, docs, encoder):
    from qdrant_client import models as m
    name = collection_name(docs)
    vectors = encoder.encode([d.embedding_text() for d in docs])
    if not client.collection_exists(name):
        client.create_collection(collection_name=name, vectors_config=m.VectorParams(
            size=vectors.shape[1], distance=m.Distance.COSINE))
    points = [m.PointStruct(id=str(uuid5(NAMESPACE_URL, "ft17/" + d.requirement_id)),
                            vector=v.tolist(), payload=asdict(d))
              for d, v in zip(docs, vectors, strict=True)]
    client.upsert(collection_name=name, points=points, wait=True)
    return name


def search(client, name, vector, current, limit=2):
    from qdrant_client import models as m
    condition = m.Filter(must=[m.FieldCondition(
        key="status", match=m.MatchValue(value="current"))]) if current else None
    hits = client.query_points(collection_name=name, query=vector.tolist(),
                               query_filter=condition, with_payload=True, limit=limit).points
    if current and any(h.payload["status"] != "current" for h in hits):
        raise RuntimeError("Historical document returned by current-only filter")
    return [(h.payload["requirement_id"], float(h.score)) for h in hits]


def run(path, encoder):
    from qdrant_client import QdrantClient
    docs = load_specs()
    cases = json.loads((DEFAULT_DOCS.parent / "cases.json").read_text(encoding="utf-8"))
    path.mkdir(parents=True, exist_ok=True)
    db = QdrantClient(path=str(path))
    try:
        name = index(db, docs, encoder)
    finally:
        db.close()
    db = QdrantClient(path=str(path))
    report = {"model": MODEL, "collection": name}
    try:
        count = db.count(collection_name=name, exact=True).count
        if count != len(docs):
            raise RuntimeError(f"Expected {len(docs)} points after reopen, got {count}")
        print(f"Reopened {name} with {count} points")
        queries = encoder.encode([case["question"] for case in cases], queries=True)
        for mode in ("context", "context_current"):
            rows = []
            for c, vec in zip(cases, queries, strict=True):
                use_filter = mode == "context_current" and current_only(c["question"])
                hits = search(db, name, vec, use_filter)
                ids = [rid for rid, score in hits]
                rows.append(dict(question=c["question"], action=c["action"],
                                 evidence=c["evidence"], ids=ids, hits=hits, filtered=use_filter))
                print(mode, c["question"], ids)
            report[mode] = dict(summary=summary(rows), rows=rows)
            print(mode, report[mode]["summary"])
    finally:
        db.close()
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    results = run(STORE, LocalEmbeddings(offline=True))
    if args.report:
        args.report.write_text(json.dumps(results, indent=2), encoding="utf-8")
