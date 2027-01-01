"""Compare FT17 rules with schema-constrained question interpretation on fixed evidence."""
import argparse
import json
from pathlib import Path
from time import perf_counter
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict
from app.ft17_evidence import decide


class Intent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    field: Literal["gap", "finish", "polymer", "unknown"]
    variant: Literal["base", "sport", "both", "unspecified"]
    period: Literal["current", "A", "B", "A_to_B", "B_to_A", "unspecified"]


def canonical(plan):
    # Translate validated fields into the existing rule engine's vocabulary.
    if plan.field == "unknown" or plan.period == "unspecified":
        return None
    variant = {"both": "base and sport", "unspecified": ""}.get(plan.variant, plan.variant)
    field = "polymer grade" if plan.field == "polymer" else plan.field
    scope = {"A": "revision A", "B": "revision B", "A_to_B": "A to B",
             "B_to_A": "B to A", "current": "current"}[plan.period]
    return f"{variant} {field} {scope}".strip()


def infer(question):
    prompt = """Parse one FT17 question into JSON. Do not answer it.
field: gap includes clearance, finish includes surface appearance, polymer means material grade.
variant: both only for an explicit comparison of base and sport. If neither is named use unspecified.
period: use current for latest, A or B for a single release, A_to_B or B_to_A for transitions.
For unsupported properties use unknown. Do not infer a missing release or variant.
Question: """ + question
    response = httpx.post("http://127.0.0.1:11434/api/generate", timeout=120, trust_env=False,
                          json={"model": "gemma2:2b", "prompt": prompt, "stream": False,
                                "format": Intent.model_json_schema(),
                                "options": {"temperature": 0, "num_predict": 128}})
    response.raise_for_status()
    data = response.json()
    if not data.get("done") or data.get("done_reason") == "length":
        raise ValueError("Incomplete model response")
    return Intent.model_validate_json(data["response"])


# Paired development probes. Gold values are for scoring only.
PROBES = [
    ("Current base nominal gap?", "What clearance applies to the latest base model?", "gap", "base", "current"),
    ("How did the base gap change from A to B?", "Compare the base gap from revision A to revision B.", "gap", "base", "A_to_B"),
    ("Did the base finish change between A and B?", "Did the base surface appearance change from release A to release B?", "finish", "base", "A_to_B"),
    ("Compare current sport and base gaps.", "Compare the latest clearances for sport versus base.", "gap", "both", "current"),
    ("What is the current nominal gap?", "What clearance applies to the latest release?", "gap", "unspecified", "current"),
    ("Which polymer grade is required for base revision B?", "Which material grade is specified for base release B?", "polymer", "base", "B"),
    ("What finish is specified for sport revision B?", "How should the sport surface look in release B?", "finish", "sport", "B"),
]


def run(rows, predict):
    saved = {r["question"]: r["sources"] for r in rows}
    if set(saved) != {p[0] for p in PROBES} or len(rows) != len(PROBES):
        raise ValueError("Use the original seven-row ft17-rag-results.json")
    records = []
    for original, alternate, field, variant, period in PROBES:
        sources = saved[original]
        gold = Intent(field=field, variant=variant, period=period)
        reference = decide(original, sources)
        for group, question in (("original", original), ("paraphrase", alternate)):
            direct = decide(question, sources)
            start = perf_counter()
            try:
                plan = predict(question)
                error = None
            except (ValueError, KeyError, TypeError) as exc:
                plan, error = None, str(exc)
            elapsed = perf_counter() - start
            normalized = canonical(plan) if plan else None
            hybrid = decide(normalized, sources) if normalized else ("review", "Check intent")
            records.append(dict(group=group, question=question, expected=gold.model_dump(),
                                predicted=plan.model_dump() if plan else None, error=error,
                                parse_s=elapsed, intent_exact=plan == gold, direct=direct,
                                hybrid=hybrid, reference=reference, direct_match=direct == reference,
                                hybrid_match=hybrid == reference))
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--rules-only", action="store_true")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Choose a new output filename.")
    rows = json.loads(args.baseline.read_text(encoding="utf-8"))["rows"]
    try:
        results = run(rows, (lambda q: None) if args.rules_only else infer)
    except httpx.HTTPError as e:
        raise SystemExit(f"Check local Ollama and schema support: {e}") from e
    for group in ("original", "paraphrase"):
        subset = [r for r in results if r["group"] == group]
        print(group, "rule output matches:", sum(r["direct_match"] for r in subset), "/7")
        if args.rules_only:
            for r in subset:
                for key in ["predicted", "error", "parse_s", "intent_exact", "hybrid", "hybrid_match"]:
                    del r[key]
        else:
            print("Valid schema:", sum(r["error"] is None for r in subset),
                  "Exact intent:", sum(r["intent_exact"] for r in subset),
                  "Hybrid output matches:", sum(r["hybrid_match"] for r in subset), "out of 7")
            for r in subset:
                if not r["intent_exact"] or not r["hybrid_match"]:
                    print(r["question"], r["predicted"], r["error"], r["hybrid"])
    with args.out.open("x", encoding="utf-8") as out:
        json.dump(results, out, indent=2)
