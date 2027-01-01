"""FT17 specification review. No evaluation cases or expected answers at runtime."""
from dataclasses import dataclass, asdict
from decimal import Decimal
from time import perf_counter
import re

from app.ft17_evidence import extract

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
        ("finish", r"\b(?:finish(?:es)?|surface appearance|surface look)\b"),
        ("polymer", r"\b(?:polymer|material) grade\b"))
        if re.search(pattern, question, re.I)]
    return fields[0] if len(fields) == 1 else "unknown"


@dataclass(frozen=True)
class Plan:
    field: str
    variant: str
    period: str

    def targets(self):
        variants = ["base", "sport"] if self.variant == "both" else [self.variant]
        return [(v, r) for v in variants for r in self.period.split("_to_")]


def parse(question):
    products = re.findall(r"\b[a-z]{2}\d+\b", question.lower())
    field = lexical_field(question)
    if any(p != "ft17" for p in products) or re.search(
            r"\b(not|except|excluding|without)\b|\b(?:revision|rev|release)\s+(?![ab]\b)\w+", question, re.I):
        field = "unknown"
    return Plan(field, *scope(question))


class Assistant:
    def __init__(self, store):
        self.store = store

    def ask(self, question):
        started = perf_counter()
        plan = parse(question)
        evidence = []
        trace = []
        comparison = None

        def finish(action, answer):
            return dict(action=action, answer=answer, intent=asdict(plan), evidence=evidence,
                        comparison=comparison, searches=trace, elapsed_ms=round(1000 * (perf_counter()-started), 1))

        if plan.field == "unknown":
            return finish("review", "Ask about one FT17 property: gap, finish or polymer grade.")
        if plan.variant == "unspecified":
            return finish("clarify", "Which FT17 variant do you mean, Base or Sport?")
        if plan.period == "unspecified":
            return finish("clarify", "Which release should I use? Specify current, A, B or A to B.")
        targets = plan.targets()
        if len(targets) > 2:
            return finish("review", "Compare one variant across revisions or two variants at one revision.")

        vector = self.store.embed(question)
        facts = []
        for variant, period in targets:
            hits = self.store.find(vector, variant, period)
            trace.append(dict(variant=variant, period=period, candidates=[
                h["requirement_id"] for h in hits]))
            matches = []
            for hit in hits:
                key = "status" if period == "current" else "revision"
                if (hit["product"], hit["variant"], hit[key]) != ("FT17", variant, period):
                    continue
                fact = extract(hit, plan.field)
                if fact:
                    matches.append((fact, hit))
            if not matches:
                return finish("abstain", "No matching evidence for this request in the retrieved specifications.")
            if len(matches) > 1:
                return finish("review", "Multiple matching requirements need review.")
            fact, hit = matches[0]
            evidence.append(hit)
            facts.append(fact)
        lines = [f"{s['variant'].title()} revision {s['revision']}: {f.display()}"
                 for f, s in zip(facts, evidence)]
        if len(facts) == 1:
            return finish("answer", lines[0])
        a, b = facts
        comparison = dict(
            kind="variants" if plan.variant == "both" else "revisions",
            items=[dict(variant=s["variant"], revision=s["revision"], value=f.value,
                        tolerance=f.tolerance, requirement_id=f.rid)
                   for s, f in zip(evidence, facts)],
            unit="mm" if plan.field == "gap" else None,
            delta=None, tolerance_change=None,
        )
        if plan.variant != "both":
            if plan.field == "gap":
                delta = Decimal(b.value) - Decimal(a.value)
                tol = "unchanged" if Decimal(a.tolerance) == Decimal(b.tolerance) else "changed"
                comparison.update(delta=f"{delta:+}", tolerance_change=tol)
                lines.append(f"Gap change {delta:+} mm. Tolerance {tol}.")
            else:
                lines.append("Unchanged." if a.value == b.value else "Changed.")
        return finish("compare", "\n".join(lines))
