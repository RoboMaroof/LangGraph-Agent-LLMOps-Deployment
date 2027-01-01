"""Replay a saved seven-case FT17 report. Only the generation prompt changes."""
import argparse
import json
from pathlib import Path
import re

from app.ft17_rag import prompt_for, review
from ingestion.local_specs import DEFAULT_DOCS
from providers.ollama_provider import OllamaProvider


def candidate(question, sources):
    evidence = "\n".join(
        f"[{s['requirement_id']}] {s['variant']} revision {s['revision']} "
        f"({s['status']}): {s['text']}" for s in sources
    )
    return f"""Answer the question using only these FT17 records.
{evidence}

Question: {question}

Rules, in order:
1. If the requested property is absent, output exactly NOT SPECIFIED.
2. If the question omits the variant and different variants have different values,
ask which variant the user means. Do not pick one.
3. If comparing two variants at one revision, give each value. Do not infer history.
4. If comparing revisions of one variant, state the old and new values in revision
order. For a dimension include its change and whether tolerance changed.
5. Cite the exact bracketed ID immediately after each supported fact.
Example format only: Alpha is 8 mm [EX-alpha-C-01]. Beta is 6 mm [EX-beta-C-01].
Use only IDs from the records above. No introduction or extra claims.
Answer:"""


def grade(text, sources, case):
    cited = set(re.findall(r"\[([^\[\]\n]+)\]", text))
    row = dict(answer=text, cited=sorted(cited), sources=sources)
    unknown = sorted(cited - {s["requirement_id"] for s in sources})
    return dict(answer=text, cited=sorted(cited), unknown=unknown, checks=review(row, case))


def replay(report, cases, provider):
    saved = {r["question"]: r for r in report["rows"]}
    if len(saved) != len(cases) or len(report["rows"]) != len(cases):
        raise ValueError("Expected the full FT17 run with one row per question.")
    pairs = []
    for i, case in enumerate(cases):
        question = case["question"]
        row = saved[question]
        sources = row["sources"]
        if not sources or (row.get("generation") or {}).get("model") != "gemma2:2b":
            raise ValueError("Expected Gemma 2 2B and saved retrieved sources.")
        pair = {"question": question, "sources": sources,
                "saved": grade(row["answer"], sources, case)}
        # Alternate order. Never put case labels or prior answers into prompts.
        arms = [("original", prompt_for), ("candidate", candidate)]
        for key, build in (arms if i % 2 == 0 else arms[::-1]):
            reply = provider.generate(build(question, sources))
            pair[key] = grade(reply.text, sources, case)
            pair[key]["provider_s"] = reply.latency_s
        pairs.append(pair)
    return pairs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.resolve() == args.baseline.resolve():
        parser.error("Choose a separate output file")
    cases = json.loads((DEFAULT_DOCS.parent / "cases.json").read_text(encoding="utf-8"))
    report = json.loads(args.baseline.read_text(encoding="utf-8"))
    pairs = replay(report, cases, OllamaProvider(model="gemma2:2b"))
    for pair in pairs:
        print("\nQ:", pair["question"])
        for key in ("original", "candidate"):
            print(key, pair[key]["answer"], pair[key]["checks"], "unknown:", pair[key]["unknown"])
    for key in ("saved", "original", "candidate"):
        scored = [p[key] for p in pairs if "all_required_ids_cited" in p[key]["checks"]]
        complete = sum(r["checks"]["all_required_ids_cited"] for r in scored)
        exact = sum(r["checks"]["all_required_ids_cited"] and
                    not r["checks"]["extra_citations"] for r in scored)
        print(f"{key}: all required IDs {complete}/{len(scored)}, exact ID set {exact}/{len(scored)}")
    args.out.write_text(json.dumps(dict(collection=report["collection"], pairs=pairs),
                                    indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
