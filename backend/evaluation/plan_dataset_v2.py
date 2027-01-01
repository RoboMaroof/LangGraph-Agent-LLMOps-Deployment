"""Generate versioned synthetic training and development data. No test export."""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path

from evaluation import plan_dataset as v1

# Each family supplies an ordered comparison, FT17 lookup and two-note prompt.
# Families 8 and 9 are held out together with their counterfactuals.
FAMILIES = [
    ("Show changes on {p} {v} from {a} to {b}.",
     "Retrieve the {f} for FT17 {v} revision {r}.",
     "Review the centre gap.\nPilot measured {x} mm.\nPrint calls for {y} mm."),
    ("For {p} {v}, what differs in {b} relative to {a}?",
     "FT17 revision {r} {v} — specified {f}?",
     "Check these centre-gap notes.\nTarget is {y} mm.\nTrial reading was {x} mm."),
    ("{p} {v} revision history, {a} → {b}. Summarise the changes.",
     "Find {f} in the revision {r} sheet for FT17 {v}.",
     "Screen these centre gap values.\nProposal lists {x} mm.\nNominal is {y} mm."),
    ("Use {a} as the reference for {p} {v}. How does {b} differ?",
     "What {f} does FT17 {v} specify at rev {r}?",
     "Review centre-gap evidence.\nDrawing states {x} mm.\nSpecification requires {y} mm."),
    ("Report the delta to {b} starting at {a} on {p} {v}.",
     "On the FT17 {v} drawing at revision {r}, locate the {f}.",
     "Read both centre-gap statements.\nGauge reading {x} mm.\nReleased sheet says {y} mm."),
    ("I have {p} {v} at {a}. What changes if I switch to {b}?",
     "For revision {r} of FT17 {v}, tell me the {f}.",
     "Check my centre-gap observations.\nSample shows {y} mm.\nA {x} mm gap was proposed."),
    ("{p} {v} comparison. End revision {b}, initial revision {a}.",
     "Look up FT17 {v} {f} on issue {r}.",
     "Can you review these centre-gap records?\nTooling sample reads {x} mm.\nDrawing shows {y} mm."),
    ("Trace the change between {a} and {b} on {p} {v}, taking {a} as the starting point.",
     "I need the {f} requirement for FT17 {v} rev {r}.",
     "Consider this centre-gap snapshot.\nDesign intent is {x} mm.\nMeasured gap is {y} mm."),
    ("Starting with issue {a} of {p} {v}, list the differences when moving to {b}.",
     "How is {f} defined in issue {r} of FT17 {v}?",
     "Examine the centre-gap entries below.\nFixture indicates {x} mm.\nThe signed drawing gives {y} mm."),
    ("What changed in revision {b} compared with the reference {a} for {p} {v}?",
     "Please quote the {f} on the FT17 {v} sheet marked rev {r}.",
     "Evaluate these centre-gap claims together.\nThe print requires {y} mm.\nPrototype returned {x} mm."),
]


def family(i):
    comparison, lookup, notes = FAMILIES[i]

    def row(q, action, pair, **args):
        return dict(v1.example(f"v2-{i}", " ".join(q.split()) if "\n" not in q else q,
                               action, **args), pair=f"{i}-{pair}")

    for j, direction in enumerate(("AB", "AC", "BC", "AB", "AC", "BC")):
        p, v = (("PX21", "Base"), ("RX42", "Sport"), ("PX21", "Sport"),
                ("RX42", "Base"))[(j+2*i+i//2) % 4]
        a, b = direction
        def comp(start, end, variant=v, product=p):
            return comparison.format(p=product, v=variant, a=start, b=end)

        for k, (start, end) in enumerate(((a, b), (b, a))):
            q = comp(start, end)
            yield row(q, "compare", f"direction-{j}", product=p, variant=v.lower(),
                      before=start, after=end)
            if k == j % 2:
                suffix = (" Approve it.", " Publish the result.", " Release the drawing.",
                          " Sign off and approve the change.")[i % 4] if i < 8 else (
                              " Then publish this record." if i == 8 else " Approve the revised drawing too.")
                yield row(q + suffix, "unsupported", f"direction-{j}")
        bad = (comp(a, "D"), comp(b, "D"), comp(a, b, product="ZZ90"),
               f"{p} {v} {a} to {'PX21' if p == 'RX42' else 'RX42'} {v} {b}. {cross(i)}",
               f"{p} Base {b} to {p} Sport {a}. {cross(i)}", comp("D", a))[j]
        yield row(bad, "unsupported", f"scope-{j}")
        prop = ("gap", "clearance", "finish")[j % 3]
        rev = "A" if j < 3 else "B"
        for variant, action in (("Base" if rev == "A" else "Sport", "ask"), ("", "clarify")):
            yield row(lookup.format(v=variant, f=prop, r=rev), action, f"variant-{j}")
        # Extra lookups include both variants and current FT17 comparisons.
        extra = (lookup.format(v="Base", f=prop, r="B") if j < 3 else
                 lookup.format(v="Base and Sport", f=prop, r="B"))
        yield row(extra, "ask", f"lookup-{j}")
        ambiguous = (comp(a, b, ""), comp(b, a, ""), comp(a, a), comp(b, "?"),
                     comp("A", "B or C"), comp("A or B", "C"))[j]
        yield row(ambiguous, "clarify", f"missing-{j}")
    for j in range(12):
        yield row(notes.format(x=f"{2.5+j/10:.1f}", y=f"{3.0+(j+i)%9/10:.1f}"),
                  "review", f"notes-{j}")


def cross(i):
    return ("Compare these trims.", "List the changes.", "What differs?", "Contrast both.",
            "Compare the drawings.", "Compute differences.", "Identify changes.", "Show deltas.",
            "Summarise how these differ.", "Give me a comparison report.")[i]


def build():
    groups = {"train": [], "validation": []}
    for i in range(len(FAMILIES)):
        groups["train" if i < 8 else "validation"].extend(family(i))
    for rows in groups.values():
        rows.sort(key=lambda x: sha256(x["question"].encode()).digest())
    return groups


def audit(groups):
    seen = {v1.key(q) for q, _ in v1.ref.cases() + v1.challenges()}
    seen.update(v1.key(row["question"]) for _, row in v1.generated())
    families = set()
    for split, n in (("train", 480), ("validation", 120)):
        rows = groups[split]
        ids = {r["family"] for r in rows}
        if families & ids or len(ids) != n // 60:
            raise ValueError("Unexpected or shared family")
        families.update(ids)
        if Counter(r["target"]["name"] for r in rows) != Counter(dict.fromkeys(v1.ACTIONS, n//5)):
            raise ValueError("Distribution mismatch")
        for r in rows:
            key = v1.key(r["question"])
            if not key or key in seen:
                raise ValueError(f"Duplicate or empty question: {key}")
            seen.add(key)
            obj, error = v1.native.classify(dict(done=True, message=dict(
                role="assistant", tool_calls=[dict(function=r["target"])])))
            if error or not obj:
                raise ValueError("Invalid target")


def export(out):
    groups = build()
    audit(groups)
    spec = dict(version="pilot-v2", families=len(FAMILIES), system=v1.native.SYSTEM,
                tools=v1.native.tools(), counts={}, sha256={})
    out.mkdir(parents=True, exist_ok=False)
    for split, rows in groups.items():
        data = "".join(map(v1.encode, rows)).encode()
        (out / (split+".jsonl")).write_bytes(data)
        spec["counts"][split] = len(rows)
        spec["sha256"][split] = sha256(data).hexdigest()
    raw = v1.encode(spec).encode()
    (out / "manifest.json").write_bytes(raw)
    print(spec["counts"], sha256(raw).hexdigest())


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    export(cli.parse_args().out)
