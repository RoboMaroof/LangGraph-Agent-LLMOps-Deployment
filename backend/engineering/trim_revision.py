"""Complete, directional comparisons for the fixed fictional trim_v2 format."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import re

DOCS = Path(__file__).resolve().parents[2] / "examples/trim_v2/docs"
PRODUCTS = ("PX21", "RX42")
VARIANTS = ("base", "sport")
REVISIONS = ("A", "B", "C")
UNITS = {"Centre clearance": "mm", "Outboard clearance": "mm",
         "Texture": None, "Colour": None, "Polymer grade": None,
         "Rib thickness": "mm", "Retaining clips": "clips", "Gloss at 60°": "GU"}
NUMBER = r"[0-9]+(?:\.[0-9]+)?"


class ReviewRequired(Exception):
    """Source integrity could not be established."""


def parse(text):
    match = re.fullmatch(
        rf"At the (centre datum|outboard end), nominal trim-to-fascia clearance is "
        rf"({NUMBER}) mm ± ({NUMBER}) mm\.", text)
    if match:
        location, value, tolerance = match.groups()
        return {location.split()[0].title() + " clearance": (value, tolerance)}
    match = re.fullmatch(r"Visible face texture: ([a-z]+(?: [a-z]+)*)\. Colour: ([a-z]+)\.", text)
    if match:
        return {"Texture": (match[1], None), "Colour": (match[2], None)}
    for field, pattern in (
        ("Polymer grade", r"Moulding substrate shall use polymer grade ([A-Z]+-[0-9]+)\."),
        ("Rib thickness", rf"Backside reinforcement ribs have nominal wall thickness ({NUMBER}) mm\."),
        ("Retaining clips", r"The assembly uses ([0-9]+) retaining clips\."),
        ("Gloss at 60°", rf"Visible surface gloss target is ({NUMBER}) GU at 60 degrees\."),
    ):
        match = re.fullmatch(pattern, text)
        if match:
            return {field: (match[1], None)}
    return {}


def read_revision(folder, product, variant, revision):
    scope = f"{product}-{variant}-{revision}"
    path = folder / (scope + ".txt")
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        raise ReviewRequired(f"Cannot read {path.name}") from exc
    status = "current" if revision == "C" else "historical"
    if not lines or lines[0] != " | ".join((product, variant, revision, status)):
        raise ReviewRequired(f"{path.name} line 1 • unexpected scope or status")
    fields, seen = {}, set()
    for number, raw in enumerate(lines[1:], 2):
        if not raw.strip() or raw.startswith("#"):
            continue
        where = f"{path.name} line {number}"
        match = re.fullmatch(rf"\[({re.escape(scope)}-[0-9]{{2}})\] (.+)", raw)
        if not match or match[1] in seen:
            raise ReviewRequired(f"{where} • invalid or duplicate source ID")
        seen.add(match[1])
        values = parse(match[2])
        if not values or fields.keys() & values.keys():
            raise ReviewRequired(f"{where} • unsupported wording or duplicate property")
        for key, (value, tolerance) in values.items():
            fields[key] = dict(value=value, tolerance=tolerance, requirement_id=match[1],
                               source=path.name, line=number, text=match[2], status=status)
    missing = UNITS.keys() - fields.keys()
    if missing:
        raise ReviewRequired(f"{path.name} • missing {', '.join(sorted(missing))}")
    return fields


def compare(product, variant, before, after, *, folder=None):
    if (product not in PRODUCTS or variant not in VARIANTS or before not in REVISIONS
            or after not in REVISIONS or before == after):
        raise ValueError("Choose one supported product and variant and two distinct revisions.")
    scope = dict(product=product, variant=variant, before=before, after=after)
    try:
        left, right = (read_revision(folder or DOCS, product, variant, rev)
                       for rev in (before, after))
    except ReviewRequired as exc:
        return dict(scope, action="review", reason=str(exc), items=[])
    items = []
    for key, unit in UNITS.items():
        a, b = left[key], right[key]
        delta = Decimal(b["value"]) - Decimal(a["value"]) if unit else None
        changed = delta != 0 if unit else a["value"] != b["value"]
        tol_changed = (a["tolerance"] is not None and
                       Decimal(a["tolerance"]) != Decimal(b["tolerance"]))
        items.append(dict(property=key, unit=unit, before=a, after=b,
                          changed=changed or tol_changed, tolerance_changed=tol_changed,
                          delta=None if delta is None else format(delta, "+" if delta else "")))
    return dict(scope, action="compare", changed_count=sum(i["changed"] for i in items), items=items)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name, choices in (("product", PRODUCTS), ("variant", VARIANTS),
                          ("before", REVISIONS), ("after", REVISIONS)):
        cli.add_argument(name, choices=choices)
    args = cli.parse_args()
    if args.before == args.after:
        cli.error("Select different revisions.")
    result = compare(**vars(args))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["action"] == "compare" else 1)
