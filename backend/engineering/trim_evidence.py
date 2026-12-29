"""Read-only lookup for controlled trim queries against the fictional v2 corpus."""
import argparse
import json
import re
from engineering.trim_revision import DOCS, ReviewRequired, read_revision

PROPERTIES = {
    "centre": "Centre clearance", "outboard": "Outboard clearance",
    "finish": "Colour", "polymer": "Polymer grade", "rib": "Rib thickness",
    "clips": "Retaining clips", "gloss": "Gloss at 60°",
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


def plan(question):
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
    # Trim v2 fixes C as current. read_revision checks the header against this rule.
    return dict(status="ready", product=product, variants=variants,
                revisions=["C"] if current else revisions, fields=fields)


def collect(request, folder=DOCS):
    """Read only scopes returned by plan. Withhold the entire result on source failure."""
    product = request["product"]
    evidence = []
    try:
        for variant in request["variants"]:
            for revision in request["revisions"]:
                rows = read_revision(folder, product, variant, revision)
                for field in request["fields"]:
                    row = rows[PROPERTIES[field]]
                    evidence.append(dict(field=field, product=product, variant=variant,
                                         revision=revision, **{key: row[key] for key in
                                         ("requirement_id", "source", "line", "status", "text")}))
    except ReviewRequired as exc:
        return stop("unavailable", str(exc))
    return {"status": "evidence", "evidence": evidence}


def lookup(question, folder=DOCS):
    request = plan(question)
    return collect(request, folder) if request["status"] == "ready" else request


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question")
    print(json.dumps(lookup(parser.parse_args().question), indent=2, ensure_ascii=False))
