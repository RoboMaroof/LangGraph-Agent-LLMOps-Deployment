"""Read-only lookup for controlled trim queries against the fictional v2 corpus."""
import argparse
import json
import re
from dataclasses import asdict
from pathlib import Path

from ingestion.local_specs import load_specs

DOCS = Path(__file__).resolve().parents[2] / "examples" / "trim_v2" / "docs"
# Match source language independently of row ID, line number and question wording.
PREFIX = {
    "centre": "At the centre datum, nominal trim-to-fascia clearance is ",
    "outboard": "At the outboard end, nominal trim-to-fascia clearance is ",
    "finish": "Visible face texture: ",
    "polymer": "Moulding substrate shall use polymer grade ",
    "rib": "Backside reinforcement ribs have nominal wall thickness ",
    "clips": "The assembly uses ",
    "gloss": "Visible surface gloss target is ",
}
ALIASES = {
    "centre": "centre gap|center gap|centre clearance|middle clearance|middle gap",
    "outboard": "outboard clearance|outboard gap|outer end clearance|far end gap",
    "finish": "colour|color|texture|colour and texture|shade",
    "polymer": "polymer|polymer grade|resin",
    "rib": "rib thickness|rib wall thickness",
    "clips": "clips|clip count|retaining clips",
    "gloss": "gloss|sheen|gloss target|60 degree finish reading",
}
FIELDS = {alias: name for name, group in ALIASES.items() for alias in group.split("|")}
QUERY = re.compile(
    r"(px21|rx42) (base|sport|both variants) "
    r"(?:(?:rev\.?|revisions?|issue) )?"
    r"(current|latest|[a-z](?: (?:to|through|and) [a-z])?)"
    r"(?:,|:)? (?:i need |give me |show |list )?(.+)"
)
HELP = "Use product, variant, revision and fields. Example: RX42 Base rev A, centre gap and gloss."


def stop(status, reason):
    return {"status": status, "reason": reason, "evidence": []}


def lookup(question, folder=DOCS):
    """Allow one varying scope dimension and at most six field lookups."""
    if not isinstance(question, str) or not question.strip() or len(question) > 512:
        return stop("clarify", HELP)
    q = " ".join(question.lower().split()).rstrip("?.")
    if re.search(r"\b(approve|release|publish|edit|modify|change|sign off|delete)\b", q):
        return stop("unsupported", "Only evidence lookup is available.")
    match = QUERY.fullmatch(q)
    if not match:
        return stop("clarify", HELP)
    product, variant, revision, requested = match.groups()
    product = product.upper()
    variants = ["base", "sport"] if variant == "both variants" else [variant]
    parts = re.split(r", *(?:and )?| and ", requested)
    parts = [part.removeprefix("the ") for part in parts]
    if any(part in ("gap", "clearance") for part in parts):
        return stop("clarify", "Specify centre or outboard clearance.")
    if any(part not in FIELDS for part in parts):
        return stop("unsupported", "Use only supported fields and one scope per request.")
    fields = list(dict.fromkeys(FIELDS[part] for part in parts))
    current = revision in ("current", "latest")
    revisions = revision.upper().split()[::2]
    if not current:
        if any(r not in ("A", "B", "C") for r in revisions):
            return stop("unsupported", "Available revisions are A, B and C.")
        if len(revisions) == 2:
            a, b = revisions
            if a == b or len(variants) > 1:
                return stop("clarify", "Select distinct revisions for one variant.")
            if " through " in revision:
                step = 1 if a < b else -1
                revisions = [chr(i) for i in range(ord(a), ord(b) + step, step)]
    if len(variants) * len(revisions) * len(fields) > 6:
        return stop("clarify", "Request at most six combinations of scope and field.")
    docs = load_specs(folder)
    evidence = []
    for v in variants:
        subset = [d for d in docs if (d.product, d.variant) == (product, v)]
        if current:
            revisions = sorted({d.revision for d in subset if d.status == "current"})
            if len(revisions) != 1:
                return stop("unavailable", "Cannot identify one current revision.")
        for rev in revisions:
            rows = [d for d in subset if d.revision == rev]
            if len({(d.source, d.status) for d in rows}) != 1:
                return stop("unavailable", "Missing or conflicting specification.")
            for field in fields:
                hits = [d for d in rows if d.text.startswith(PREFIX[field])]
                if field == "clips":
                    hits = [d for d in hits if d.text.endswith(" retaining clips.")]
                if len(hits) != 1:
                    return stop("unavailable", f"Missing or conflicting evidence for {field}.")
                d = hits[0]
                evidence.append(dict(field=field, **asdict(d)))
    return {"status": "evidence", "evidence": evidence}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question")
    print(json.dumps(lookup(parser.parse_args().question), indent=2, ensure_ascii=False))
