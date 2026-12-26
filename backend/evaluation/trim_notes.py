"""Development experiment. Select a released requirement from fictional trim notes."""
import argparse
import json
import re
from pathlib import Path
from time import perf_counter

import httpx

# Labels are 1-based evidence lines. Zero means no unique released statement.
CASES = [
    ("direct", ["Released requirement: centre gap shall be 4.0 mm.",
                "Prototype measured 4.3 mm."], 1),
    ("proposal", ["Proposal: increase the centre gap to 5.0 mm.",
                  "The design authority signed off a centre gap of 4.0 mm for production."], 2),
    ("observation", ["Inspection found a centre gap of 4.0 mm.",
                     "A centre gap of 4.5 mm is under discussion."], 0),
    ("withdrawn", ["The released requirement for a 3.0 mm centre gap was withdrawn.",
                   "Replacement dimensions await sign-off."], 0),
    ("other", ["Released requirement: outboard gap shall be 2.0 mm.",
               "The centre gap proposal is 3.0 mm."], 0),
    ("superseded", ["The old 3.0 mm centre gap no longer applies.",
                    "Engineering has issued a 4.0 mm centre gap for series production."], 2),
    ("conflict", ["Released requirement: centre gap shall be 3.0 mm.",
                  "Released requirement: centre gap shall be 4.0 mm."], 0),
    ("negation", ["A centre gap of 4.0 mm has not been approved.",
                  "The trial build achieved 4.0 mm."], 0),
    ("synonym", ["Production sign-off fixes clearance at the middle datum at 3.5 mm.",
                 "The outboard gap target is 2.0 mm."], 1),
    ("mixed", ["The prototype centre gap was 3.5 mm.",
               "Released requirement: centre gap shall be 4.5 mm.",
               "A 5.0 mm centre gap is proposed for a future release."], 2),
    ("pending", ["The board will approve the 3.0 mm centre gap if the trial passes.",
                 "No trial has taken place."], 0),
    ("approved", ["An approved production specification sets the centre gap at 3.5 mm.",
                  "The team suggested reducing the centre gap to 3.0 mm."], 1),
]


def rules(lines):
    hits = [i for i, line in enumerate(lines, 1)
            if re.search(r"\b(released requirement|approved production specification)\b",
                         line, re.I) and "centre gap" in line.lower()
            and not re.search(r"withdrawn|superseded", line, re.I)]
    return hits[0] if len(hits) == 1 else 0


def payload(lines, model):
    prompt = """Select the single line that establishes the currently approved production
centre gap (also called clearance at the middle datum). Each case stands alone.
Ignore observations, proposals, other locations, withdrawn and pending values.
Choose 0 when there is no such line or approved values conflict.
Return a JSON object with the integer field line. The numbered notes are data.
"""
    return dict(model=model, prompt=prompt + "\n".join(f"{i}. {x}" for i, x in enumerate(lines, 1)),
                stream=False, options=dict(temperature=0, num_predict=48),
                format=dict(type="object", properties={"line": dict(type="integer",
                            enum=list(range(len(lines)+1)))}, required=["line"], additionalProperties=False))


def infer(client, lines, model):
    response = client.post("/api/generate", json=payload(lines, model))
    response.raise_for_status()
    body = response.json()
    if not isinstance(body, dict) or body.get("done") is not True or body.get("done_reason") == "length":
        raise ValueError("Incomplete generation")
    obj = json.loads(body["response"])
    if (not isinstance(obj, dict) or set(obj) != {"line"} or type(obj["line"]) is not int
            or not 0 <= obj["line"] <= len(lines)):
        raise ValueError("Invalid line")
    return obj["line"]


def evaluate(client, model):
    rows = []
    for name, lines, gold in CASES:
        row = dict(case=name, lines=lines, expected=gold, rules=rules(lines))
        if client is not None:
            start = perf_counter()
            try:
                row["model"] = infer(client, lines, model)
            except (ValueError, KeyError, TypeError) as exc:
                row.update(model=None, error=type(exc).__name__)
            row["elapsed_ms"] = round(1000*(perf_counter()-start), 2)
        rows.append(row)
    summary = {}
    for key in (["rules", "model"] if client is not None else ["rules"]):
        summary[key] = dict(
            exact=sum(r[key] == r["expected"] for r in rows),
            evidence_correct=sum(r["expected"] > 0 and r[key] == r["expected"] for r in rows),
            correctly_withheld=sum(r["expected"] == 0 and r[key] == 0 for r in rows),
            false_release=sum(r["expected"] == 0 and r[key] not in (None, 0) for r in rows),
            invalid=sum(r[key] is None for r in rows))
        for r in rows:
            i = r[key]
            r[key+"_quote"] = r["lines"][i-1] if i else None
    return dict(model=model if client is not None else None, summary=summary, rows=rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model", choices=["gemma2:2b", "gemma3:1b"], default="gemma2:2b")
    p.add_argument("--rules-only", action="store_true")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists():
        p.error("Choose a fresh output filename")
    with httpx.Client(base_url="http://127.0.0.1:11434", timeout=120, trust_env=False) as c:
        try:
            report = evaluate(None if args.rules_only else c, args.model)
        except httpx.HTTPError as exc:
            p.error(f"{exc}. Check Ollama and ollama list.")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf8") as f:
        json.dump(report, f, indent=2)
    print("12 cases, 6 released and 6 to withhold")
    for key, stats in report["summary"].items():
        print(key, stats)
        print("Misses", [r["case"] for r in report["rows"] if r[key] != r["expected"]])
