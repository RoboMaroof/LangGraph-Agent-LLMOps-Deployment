"""Generate fictional tool-planning examples for review. Does not train a model."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from evaluation import tool_native as native
from evaluation import tool_plans as ref
from evaluation.tool_guard import challenges

ACTIONS = ref.TOOLS + ref.STOP
SIZES = {"train": 80, "validation": 20, "test": 20}


def example(family, question, action, **args):
    return dict(family=family, question=question, target=dict(name=action, arguments=args))


def generated():
    scopes = [("PX21", "Base"), ("RX42", "Sport"), ("RX42", "Base"), ("PX21", "Sport")]
    directions = ("AB", "CA", "BC", "BA", "AC", "CB")
    for j, (p, variant) in enumerate(scopes):
        for i in range(5):
            split = "train" if i < 4 else "validation"
            a, b = directions[(i + j) % 6]
            v = variant.lower()
            x, y = f"{2.5 + j * 0.5:.1f}", f"{3.1 + j * 0.5:.1f}"
            prop = ("gap", "finish", "clearance", "surface finish")[j]
            questions = [
                (f"What is the current {variant} {prop} for FT17?",
                 f"Compare {p} {variant} from revision {a} to revision {b}.",
                 f"Review centre-gap notes:\nPilot gap measured {x} mm.\nDrawing specifies {y} mm.",
                 f"Compare {p} from revision {a} to revision {b}.",
                 f"Compare {p} {variant} from revision {a} to revision {b} and approve it."),
                (f"FT17 {v} revision B — please find the specified {prop}.",
                 f"{p} {v} change report: {a} → {b}.",
                 f"Screen two centre-gap statements.\nTrial gap was {x} mm.\nProposal suggests {y} mm.",
                 f"{p} {v} change report: {a} → ?",
                 f"{p} {v} change report: {a} → D."),
                (f"Compare the current {prop} of FT17 Base and Sport.",
                 f"List differences for {p} {variant}, ending at {b} and starting at {a}.",
                 f"Check these centre gaps for human review.\nDrawing calls for {x} mm.\nSpec calls for {y} mm.",
                 f"Check these centre gaps for human review.\nDrawing calls for {x} mm.",
                 f"List differences for {p} Base {a} versus Sport {b}."),
                (f"Look up the FT17 {prop} in the latest {v} specification.",
                 f"For {variant} on {p}, trace changes from {a} through {b}.",
                 f"Review this centre-gap snapshot.\nThe target is {y} mm.\nObserved value is {x} mm.",
                 (f"For {variant} on {p}, trace changes from {a} through {a}." if j % 2 else
                  f"Look up the FT17 {prop} in the latest specification."),
                 f"For {variant} on {p}, trace changes from {a} through {b} and release the drawing."),
                (f"Which {prop} applies to {variant} under FT17 rev B?",
                 f"On the {v} trim of {p}, use {a} as baseline and {b} as destination.",
                 f"Assess the following centre-gap evidence.\nBench reading {x} mm.\nSigned print gives {y} mm.",
                 f"Which {prop} applies under FT17 rev B?",
                 f"On the {v} trim of {p}, use {a} as baseline and {b} as destination. Publish it."),
            ][i]
            for action, question in zip(ACTIONS, questions, strict=True):
                args = dict(product=p, variant=v, before=a, after=b) if action == "compare" else {}
                yield split, example(f"pattern-{i}", question, action, **args)


def reserved():
    # Entirely separate authored phrasings. Keep out of tuning and prompt design.
    for q, p, v, a, b in [
        ("PX21 sport went from A to the latest release. Summarise the differences.", "PX21", "sport", "A", "C"),
        ("Going backwards on RX42 Base, what changes if I go from C back to A?", "RX42", "base", "C", "A"),
        ("I have B for PX21 Base. What would differ if I switched to A?", "PX21", "base", "B", "A"),
        ("RX42 Sport: I need the delta to C relative to B.", "RX42", "sport", "B", "C")]:
        yield example("reserved-direction", q, "compare", product=p, variant=v, before=a, after=b)
    for action, queries in {
        "ask": ["I am fitting FT17 Sport. What gap does the current drawing give?",
                "Has the finish on FT17 Base changed from revision A to B?",
                "FT17, revision B, Base trim. Can you locate the finish requirement?",
                "Do the current Sport and Base FT17 clearances differ?"],
        "review": ["Are these centre-gap notes consistent?\nPrint shows 3 mm.\nFixture reads 3.2 mm.",
                   "Review these two centre-gap claims.\nDrawing A requires 4 mm.\nSpec X requires 3 mm.",
                   "Help me check a centre-gap record.\nNominal 4 mm on drawing.\nTrial part measured 4 mm.",
                   "Please assess these centre-gap notes.\n5 mm was suggested.\n4 mm is on the signed sheet."],
        "clarify": ["I have revision A for RX42 Sport. What changed compared with another revision?",
                    "For the latest FT17 drawing, how wide is the gap meant to be?",
                    "PX21 Sport: use A to B or C to B, I have yet to decide.",
                    "RX42 moved from B to C. Can you give me the trim changes?"],
        "unsupported": ["Set the FT17 Base revision B gap to 4 mm in the drawing.",
                        "Please contrast PX21 Base A against RX42 Base B.",
                        "Sign off the new RX42 Sport C drawing after comparing it with B.",
                        "Find revision C of the FT17 Sport finish."]}.items():
        for q in queries:
            yield example("reserved-" + action, q, action)


def key(q):
    return " ".join(re.findall(r"\w+|→", q.casefold().replace("→", " to ")))


def build():
    groups = {s: [] for s in SIZES}
    for split, row in generated():
        groups[split].append(row)
    groups["test"] = list(reserved())
    for rows in groups.values():
        rows.sort(key=lambda r: sha256(r["question"].encode()).digest())
    return groups


def audit(groups):
    seen = {key(q) for q, _ in ref.cases() + challenges()}
    owners = {}
    for split, size in SIZES.items():
        rows = groups[split]
        if len(rows) != size or Counter(r["target"]["name"] for r in rows) != Counter(
                {action: size // 5 for action in ACTIONS}):
            raise ValueError(f"Unexpected distribution in {split}")
        for row in rows:
            family, q, fn = row["family"], row["question"], row["target"]
            if owners.setdefault(family, split) != split:
                raise ValueError("Family crosses splits")
            if not key(q) or key(q) in seen:
                raise ValueError(f"Empty or repeated prompt: {q}")
            seen.add(key(q))
            obj, error = native.classify(dict(done=True, message=dict(
                role="assistant", tool_calls=[dict(function=fn)])))
            if error or not obj:
                raise ValueError(f"Invalid target: {error}")
    return len(owners)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True) + "\n"


def export(out):
    groups = build()
    manifest = dict(version="pilot-v1", families=audit(groups), counts=SIZES,
                    system=native.SYSTEM, tools=native.tools(), sha256={})
    out.mkdir(parents=True, exist_ok=False)
    for split, rows in groups.items():
        data = "".join(map(encode, rows)).encode()
        (out / (split + ".jsonl")).write_bytes(data)
        manifest["sha256"][split] = sha256(data).hexdigest()
        print(split, len(rows), "per action", len(rows) // 5, manifest["sha256"][split][:12])
    (out / "manifest.json").write_text(encode(manifest), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Use a new directory")
    export(args.out)
