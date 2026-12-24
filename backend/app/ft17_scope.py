"""Retrospective FT17 intent ablation. No Ollama or database calls."""
import argparse
import json
import re
from pathlib import Path

from app.ft17_intent import Intent, PROBES, canonical
from app.ft17_evidence import decide


def scope(question):
    q = question.lower()
    names = set(re.findall(r"\b(?:base|sport)\b", q))
    variant = "both" if len(names) == 2 else next(iter(names), "unspecified")
    prefix = r"(?:(?:revision|release|rev)\s+)?"
    pair = re.search(r"\b" + prefix + r"([ab])\s+(to|and)\s+" + prefix + r"([ab])\b", q)
    singles = re.findall(r"\b(?:revision|release|rev)\s+([ab])\b", q)
    now = bool(re.search(r"\b(current|latest)\b", q))
    period = "unspecified"
    if now and not singles and not pair:
        period = "current"
    elif not now and pair and pair[1] != pair[3]:
        period = pair[1].upper() + "_to_" + pair[3].upper()
    elif not now and not pair and len(singles) == 1:
        period = singles[0].upper()
    return variant, period


def lexical_field(question):
    fields = [field for field, pattern in (
        ("gap", r"\b(?:gaps?|clearances?)\b"),
        ("finish", r"\b(?:finish|surface appearance|surface look)\b"),
        ("polymer", r"\b(?:polymer|material) grade\b"))
        if re.search(pattern, question, re.I)]
    return fields[0] if len(fields) == 1 else "unknown"


def plans(question, model):
    variant, period = scope(question)
    return {
        "model": model,
        "variant_only": Intent(field=model.field, variant=variant, period=model.period),
        "variant_period": Intent(field=model.field, variant=variant, period=period),
        "lexical_control": Intent(field=lexical_field(question), variant=variant, period=period),
    }


def evaluate(rows, baseline):
    lookup = {q: a for a, b, *_ in PROBES for q in (a, b)}
    sources = {r["question"]: r["sources"] for r in baseline["rows"]}
    if len(rows) != len(lookup) or {r["question"] for r in rows} != set(lookup):
        raise ValueError("Expected the full 14-row intent experiment")
    results = []
    for row in rows:
        q = row["question"]
        if not row.get("predicted"):
            raise ValueError("This diagnostic requires valid saved intents for every probe")
        alternatives = plans(q, Intent.model_validate(row["predicted"]))
        gold = Intent.model_validate(row["expected"])
        for arm, plan in alternatives.items():
            normalized = canonical(plan)
            output = decide(normalized, sources[lookup[q]]) if normalized else ("review", "Check intent")
            results.append(dict(arm=arm, group=row["group"], question=q, predicted=plan.model_dump(),
                                expected=gold.model_dump(), exact=plan == gold, output=output,
                                agreement=list(output) == list(row["reference"])))
    return results


def summarize(results):
    for arm in dict.fromkeys(r["arm"] for r in results):
        sample = [r for r in results if r["arm"] == arm]
        fields = {k: sum(r["predicted"][k] == r["expected"][k] for r in sample)
                  for k in ("field", "variant", "period")}
        print(arm, fields, "exact", sum(r["exact"] for r in sample),
              "output agreement", sum(r["agreement"] for r in sample), "of", len(sample))
        if arm == "variant_period":
            for r in sample:
                if not r["exact"]:
                    print("  Miss:", r["question"], r["predicted"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("intents", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("--out", type=Path, help="Save a new JSON file. Omit to print only.")
    args = parser.parse_args()
    data = evaluate(json.loads(args.intents.read_text(encoding="utf-8")),
                    json.loads(args.baseline.read_text(encoding="utf-8")))
    summarize(data)
    if args.out is not None:
        try:
            with args.out.open("x", encoding="utf-8") as out:
                json.dump(data, out, indent=2)
        except FileExistsError:
            parser.error(f"{args.out} already exists. Choose a new --out path or omit --out.")
