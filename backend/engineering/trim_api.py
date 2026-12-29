"""Read-only interface to the trim_v2 comparison tool."""
from fastapi import APIRouter, HTTPException

from engineering.contracts import ComparisonRequest, EvidenceRequest
from engineering.trim_graph import run_evidence
from engineering.trim_revision import compare

trim_router = APIRouter()


@trim_router.post("/compare-revisions")
def compare_revisions(request: ComparisonRequest):
    if request.before == request.after:
        raise HTTPException(422, "Select different revisions.")
    return compare(**request.model_dump())


@trim_router.post("/trim-evidence")
def trim_evidence(request: EvidenceRequest):
    return run_evidence(request.question)
