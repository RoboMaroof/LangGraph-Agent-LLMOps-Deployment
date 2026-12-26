"""FT17 source-backed regression gate. Run against a live local /ask API."""
import argparse
from dataclasses import asdict
from decimal import Decimal
import json
from pathlib import Path
import re

import httpx

from evaluation.ft17_benchmark import CASES
from ingestion.local_specs import load_specs


# Fixed expectations for scope. Only the question is sent to the API.
GOLD = {k: (q, action, re.findall(r"\[(FT17-[^\]]+)\]", answer), answer)
        for k, (q, action, _, answer, _) in CASES.items()}
GOLD.update({
    "finish_revisions": ("Did the base finish change between A and B?", "compare",
                         ["FT17-base-A-02", "FT17-base-B-02"], None),
    "finish_variants": ("Compare current base and sport finishes.", "compare",
                        ["FT17-base-B-02", "FT17-sport-B-02"], None),
    "sport": ("Latest sport clearance?", "answer", ["FT17-sport-B-01"], None),
    "base_finish": ("Base finish in revision A?", "answer", ["FT17-base-A-02"], None),
})
CITE = re.compile(r"\[([^\]]+)\]")


def reference(doc):
    # Deliberately independent of the application's extract() and display().
    text = doc["text"]
    if text.startswith("The visible finish shall be "):
        value = text.removeprefix("The visible finish shall be ").removesuffix(".")
        tolerance = None
        label = value
    else:
        numbers = re.findall(r"(\d+\.\d+) mm", text)
        if len(numbers) != 2 or "nominal trim-to-fascia gap" not in text:
            raise ValueError("Unrecognised FT17 source")
        value, tolerance = numbers
        label = f"{value} mm ± {tolerance} mm"
    item = {k: doc[k] for k in ("variant", "revision", "requirement_id")}
    item.update(value=value, tolerance=tolerance)
    line = f"{doc['variant'].title()} revision {doc['revision']}: {label} [{doc['requirement_id']}]"
    return line, item


def render(docs):
    lines, items = map(list, zip(*(reference(d) for d in docs)))
    comparison = None
    if len(items) == 2:
        a, b = items
        revisions = a["variant"] == b["variant"]
        numeric = a["tolerance"] is not None
        delta = change = None
        if revisions and numeric:
            delta = f"{Decimal(b['value']) - Decimal(a['value']):+}"
            change = "unchanged" if a["tolerance"] == b["tolerance"] else "changed"
            lines.append(f"Gap change {delta} mm. Tolerance {change}.")
        elif revisions:
            lines.append("Unchanged." if a["value"] == b["value"] else "Changed.")
        comparison = dict(kind="revisions" if revisions else "variants", items=items,
                          delta=delta, tolerance_change=change, unit="mm" if numeric else None)
    return "\n".join(lines), comparison


def grade(name, body, sources):
    _, action, required, fallback = GOLD[name]
    cites = CITE.findall(body["answer"])
    evidence = body["evidence"]
    checks = {"route": body["action"] == action}
    if not required:
        checks["non_answer"] = (body["answer"] == fallback and evidence == []
                                and body["comparison"] is None)
        return checks
    checks["scope"] = cites == required
    ids = [d["requirement_id"] for d in evidence]
    checks["provenance"] = bool(cites) and cites == ids and all(
        rid in sources and all(d.get(k) == v for k, v in sources[rid].items())
        for rid, d in zip(ids, evidence))
    checks["supported_text"] = checks["comparison_data"] = False
    if 1 <= len(cites) <= 2 and len(set(cites)) == len(cites) and all(c in sources for c in cites):
        answer, comparison = render([sources[c] for c in cites])
        checks["supported_text"] = body["answer"] == answer
        checks["comparison_data"] = body["comparison"] == comparison
    return checks


def run(client):
    sources = {p.requirement_id: asdict(p) for p in load_specs()}
    rows = []
    for name, (question, _, required, _) in GOLD.items():
        keys = ["route"] + (["scope", "provenance", "supported_text", "comparison_data"]
                            if required else ["non_answer"])
        row = dict(case=name, checks=dict.fromkeys(keys, False))
        try:
            response = client.post("/ask", json={"question": question})
            response.raise_for_status()
            body = response.json()
            row["checks"] = grade(name, body, sources)
            row["trace_id"] = body.get("trace_id")
        except (httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError) as exc:
            row["error"] = type(exc).__name__
        row["passed"] = all(row["checks"].values())
        rows.append(row)
    metrics = {}
    for key in sorted({k for row in rows for k in row["checks"]}):
        scores = [row["checks"][key] for row in rows if key in row["checks"]]
        metrics[key] = dict(passed=sum(scores), total=len(scores))
    return dict(suite="ft17-quality-v1", passed=sum(r["passed"] for r in rows),
                total=len(rows), metrics=metrics, cases=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out and args.out.exists():
        parser.error("Choose a new output path.")
    with httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False, timeout=30) as client:
        report = run(client)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf8") as f:
            json.dump(report, f, indent=2)
    print("Cases", report["passed"], "/", report["total"])
    for key, score in report["metrics"].items():
        print(key, score["passed"], "/", score["total"])
    for row in report["cases"]:
        if not row["passed"]:
            print(row)
    raise SystemExit(int(report["passed"] != report["total"]))
