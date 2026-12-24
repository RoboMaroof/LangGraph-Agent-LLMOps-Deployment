"""Deterministic reference for the FT17 development vocabulary. No LLM calls."""
import argparse
from dataclasses import dataclass
from decimal import Decimal
import json
from pathlib import Path
import re

from ingestion.local_specs import DEFAULT_DOCS

NUMBER = r"(\d+(?:\.\d+)?)"
GAP = re.compile(r"nominal trim-to-fascia gap shall be " + NUMBER +
                 r" mm with a tolerance of (?:\+/-|±) " + NUMBER + r" mm\.", re.I)


@dataclass(frozen=True)
class Fact:
    rid: str
    value: str
    tolerance: str | None = None

    def display(self):
        if self.tolerance is None:
            return f"{self.value} [{self.rid}]"
        return f"{self.value} mm ± {self.tolerance} mm [{self.rid}]"


def extract(source, field):
    text = source["text"]
    if field == "gap":
        match = GAP.search(text)
    elif field == "finish":
        match = re.fullmatch(r"The visible finish shall be (.+)\.", text, re.I)
    else:
        match = re.fullmatch(r"The polymer grade shall be (.+)\.", text, re.I)
    return Fact(source["requirement_id"], *match.groups()) if match else None


def decide(question, sources):
    q = question.lower()
    fields = [name for name, pattern in (("gap", r"\bgaps?\b"), ("finish", r"\bfinish\b"),
                                         ("polymer", r"\bpolymer grade\b")) if re.search(pattern, q)]
    variants = [v for v in ("base", "sport") if re.search(rf"\b{v}\b", q)]
    if len(fields) != 1:
        return "review", "Unsupported or compound property request."
    field = fields[0]
    if not variants:
        return "clarify", "Which FT17 variant do you mean, base or sport?"
    transition = re.search(r"\b([ab])\s+(?:to|and)\s+([ab])\b", q)
    revision = re.search(r"\brevision\s+([ab])\b", q)
    if transition and (len(variants) != 1 or transition[1] == transition[2]):
        return "review", "Check comparison scope."
    if transition:
        targets = [(variants[0], r.upper()) for r in transition.groups()]
    elif revision or re.search(r"\bcurrent\b", q):
        targets = [(v, revision[1].upper() if revision else None) for v in variants]
    else:
        return "review", "Specify current or an explicit revision."
    facts = []
    for variant, rev in targets:
        matches = [s for s in sources if s["variant"] == variant and
                   (s["revision"] == rev if rev else s["status"] == "current")]
        values = [f for s in matches if (f := extract(s, field)) is not None]
        if not values:
            return "abstain", "NOT SPECIFIED"
        if len(values) != 1:
            return "review", "Multiple matching records. Check the source."
        facts.append(values[0])
    if len(facts) == 1:
        return "answer", facts[0].display()
    a, b = facts
    if not transition:
        return "compare", f"Base: {a.display()}. Sport: {b.display()}."
    summary = f"{targets[0][1]}: {a.display()}. {targets[1][1]}: {b.display()}."
    if field == "gap":
        delta = Decimal(b.value) - Decimal(a.value)
        direction = "increased" if delta > 0 else "decreased" if delta < 0 else "unchanged"
        tol = "unchanged" if Decimal(a.tolerance) == Decimal(b.tolerance) else "changed"
        return "compare", f"{summary} Gap {direction} ({delta:+} mm). Tolerance {tol}."
    return "compare", summary + (" Unchanged." if a.value == b.value else " Changed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    rows = json.loads(args.baseline.read_text(encoding="utf-8"))["rows"]
    cases = json.loads((DEFAULT_DOCS.parent / "cases.json").read_text(encoding="utf-8"))
    if len(rows) != len(cases) or {r["question"] for r in rows} != {c["question"] for c in cases}:
        parser.error("Expected the full FT17 baseline, not the prompt comparison.")
    results = []
    for row in rows:
        question = row["question"]
        action, answer = decide(question, row["sources"])
        # Evaluate only after generation. No gold labels enter decide().
        case = next(c for c in cases if c["question"] == question)
        ids = set(re.findall(r"\[([^\]]+)\]", answer))
        score = ids == set(case["evidence"]) if case["action"] in ("answer", "compare") else None
        results.append(dict(question=question, action=action, answer=answer,
                            action_match=action == case["action"], exact_ids=score))
        print(question, "->", answer)
    print("Action matches:", sum(r["action_match"] for r in results), "/", len(results))
    print("Exact ID sets:", sum(r["exact_ids"] is True for r in results), "/",
          sum(r["exact_ids"] is not None for r in results))
    with args.out.open("x", encoding="utf-8") as out:
        json.dump(results, out, indent=2)


if __name__ == "__main__":
    main()
