"""Preview one bounded engineering request. Never dispatch a tool here."""
import argparse
import json
import os
import re
from types import MappingProxyType

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from engineering.contracts import ComparisonRequest, EvidenceRequest, Question, Snapshot
from engineering.trim_evidence import plan as evidence_plan

TOOLS = MappingProxyType({
    "ask": ("/ask", Question),
    "review": ("/review-notes", Snapshot),
    "compare": ("/compare-revisions", ComparisonRequest),
    "evidence": ("/trim-evidence", EvidenceRequest),
})
preview_router = APIRouter()


class Preview(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=4096)


def stop(action, reason):
    return dict(action=action, reason=reason, arguments={}, executed=False)


def propose(action, **values):
    path, schema = TOOLS[action]
    try:
        body = schema.model_validate(values, strict=True)
    except ValidationError:
        return stop("clarify", "Check the input length and required fields.")
    # Do not echo potentially private engineering statements in the preview.
    args = {"line_count": len(body.lines)} if action == "review" else body.model_dump()
    return dict(action=action, endpoint=path, arguments=args, executed=False)


# Roles determine direction even when the destination appears first.
_SCOPE = r"(?P<product>px21|rx42) (?P<variant>base|sport)"
_REV = r"(?:(?:rev(?:ision)?\.?|issue) )?"
_START = _REV + r"(?P<before>[a-z])"
_END = _REV + r"(?P<after>[a-z])"
COMPARISONS = tuple(re.compile(pattern) for pattern in (
    rf"(?:compare|what changed (?:on|for)) {_SCOPE} (?:from )?{_START} (?:to|→) {_END}",
    rf"starting (?:with|at) {_START} (?:of|for) {_SCOPE},? "
    rf"(?:list|show) (?:the )?differences when moving to {_END}",
    rf"what changed in {_END} compared (?:with|to) (?:the )?reference {_START} for {_SCOPE}",
    rf"for {_SCOPE},? (?:show|give) (?:the )?delta ending at {_END},? starting at {_START}",
))


def comparison_roles(question):
    for pattern in COMPARISONS:
        match = pattern.fullmatch(question)
        if match:
            return match.group("product", "variant", "before", "after")
    return None


FT17 = re.compile(
    r"(?:(?:what is|show|give me|compare) (?:the )?)?"
    r"(?:(current|latest) )?ft17 (base|sport|base and sport|sport and base) "
    r"(gaps?|finish|polymer grade)(?: (?:in |at |from )?(?:revision |rev )?([a-z])"
    r"(?: to (?:revision |rev )?([a-z]))?)?")
WRITE = re.compile(r"\b(?:approve|publish|release|delete|modify|change|edit|sign[ -]?off|update)\b")


# Only recover fully specified comparisons after the existing router abstains.
_FROM = _REV + r'(?P<before>[abc])'
_TO = _REV + r'(?P<after>[abc])'
_REQUEST = r'(?:(?:show(?: me)?|give me) (?:the )?(?:changes|differences|delta)|what differs|what changed)'
_EXTRA_COMPARISONS = tuple(re.compile(pattern) for pattern in (
    rf'(?:compare|{_REQUEST}(?: on| for)?) {_SCOPE} (?:(?:going|moving|on moving) )?from {_FROM} to {_TO}',
    rf'for {_SCOPE} {_REQUEST} from {_FROM} to {_TO}',
    rf'compare {_SCOPE} to {_TO} from {_FROM}',
    rf'for {_SCOPE} compare {_TO} against (?:the )?(?:reference|baseline) {_FROM}',
    rf'compare {_TO} against (?:the )?(?:reference|baseline) {_FROM} for {_SCOPE}',
    rf'(?:show|what differs in) {_TO} relative to {_FROM} (?:for|on) {_SCOPE}',
    rf'for {_SCOPE} (?:show|what is new in) {_TO} relative to {_FROM}',
    rf'{_REQUEST} (?:on|for) {_SCOPE} (?:target|ending at) {_TO} (?:baseline|reference|starting at) {_FROM}',
    rf'{_REQUEST} (?:on|for) {_SCOPE} (?:baseline|reference|starting at) {_FROM} target {_TO}',
    rf'for {_SCOPE} (?:reference|baseline|starting at) {_FROM} target {_TO}\.? {_REQUEST}',
    rf'for {_SCOPE} target {_TO} (?:reference|baseline|starting at) {_FROM}\.? {_REQUEST}',
    rf'for {_SCOPE} {_REQUEST} ending at {_TO} starting at {_FROM}',
    rf'(?:show how {_SCOPE} evolved) between {_FROM} and {_TO} in that order',
    rf'{_REQUEST} (?:on|for) {_SCOPE} between {_FROM} and {_TO} in that order',
    rf'against {_FROM} as (?:the )?starting point {_REQUEST} (?:on|for) {_SCOPE} in {_TO}',
    rf'using {_FROM} as (?:the )?starting point compare {_SCOPE} with {_TO}',
    rf'use {_SCOPE} {_FROM} as (?:the )?(?:baseline|reference) and (?:compare|show changes in) {_TO}',
    rf'(?:what is the difference|{_REQUEST}) going from {_FROM} to {_TO} on {_SCOPE}',
))


def preview(question):
    base = _primary_preview(question)
    if base["action"] != "clarify" or os.getenv("FT17_DIRECTION_FALLBACK") != "1":
        return base
    if not re.fullmatch(r"[a-zA-Z0-9 ,.]+[?.]?", question):
        return base
    text = " ".join(question.lower().replace(",", " ").split()).removesuffix("?").removesuffix(".")
    for pattern in _EXTRA_COMPARISONS:
        match = pattern.fullmatch(text)
        if match and match["before"] != match["after"]:
            return propose("compare", product=match["product"].upper(), variant=match["variant"],
                           before=match["before"].upper(), after=match["after"].upper())
    return base


def _primary_preview(question):
    text = question.strip()
    lines = text.splitlines()
    if lines and re.fullmatch(r"review (?:these )?(?:centre-gap )?notes:", lines[0].strip(), re.I):
        if any(WRITE.search(line.lower()) for line in lines[1:]):
            return stop("unsupported", "Separate note review from modification requests.")
        if len(lines) < 3:
            return stop("clarify", "Provide at least two independent statements on separate lines.")
        return propose("review", lines=lines[1:])
    q = " ".join(text.lower().split()).rstrip("?.")
    if WRITE.search(q):
        return stop("unsupported", "Only read-only engineering tasks are available.")
    if len(lines) != 1 or re.search(r"\bor\b", q):
        return stop("clarify", "Submit one unambiguous request.")
    if len(set(re.findall(r"\b[a-z]{2}\d+\b", q))) > 1:
        return stop("unsupported", "Use one product per request.")
    if roles := comparison_roles(q):
        product, variant, a, b = roles
        if a not in "abc" or b not in "abc":
            return stop("unsupported", "Trim revisions are A, B and C.")
        if a == b:
            return stop("clarify", "Choose two distinct revisions.")
        return propose("compare", product=product.upper(), variant=variant,
                       before=a.upper(), after=b.upper())
    if match := FT17.fullmatch(q):
        current, variant, field, a, b = match.groups()
        if any(r and r not in ("a", "b") for r in (a, b)):
            return stop("unsupported", "FT17 supports revisions A and B.")
        if bool(current) == bool(a) or (b and (a == b or "and" in variant)):
            return stop("clarify", "Choose current or explicit revisions for one comparison.")
        period = "current" if current else "revision " + a.upper()
        if b:
            period += " to " + b.upper()
        return propose("ask", question=f"FT17 {variant} {field} {period}")
    if re.match(r"(px21|rx42) ", q):
        decision = evidence_plan(text)
        if decision["status"] == "ready":
            return propose("evidence", question=text)
        return stop(decision["status"], decision["reason"])
    if re.search(r"\b(?:ft17|px21|rx42)\b", q):
        return stop("clarify", "Specify product, variant, revision and task in a supported form.")
    return stop("unsupported", "Use FT17, PX21, RX42 or a labelled note review.")


@preview_router.post("/route-preview")
def route_preview(body: Preview):
    return JSONResponse(preview(body.question), headers={"Cache-Control": "no-store"})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question")
    body = Preview(question=parser.parse_args().question)
    print(json.dumps(preview(body.question), indent=2, ensure_ascii=False))
