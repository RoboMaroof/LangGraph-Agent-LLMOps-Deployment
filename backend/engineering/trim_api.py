"""Read-only interface to the trim_v2 comparison tool."""
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict

from engineering.trim_revision import compare

trim_router = APIRouter()


class ComparisonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product: Literal["PX21", "RX42"]
    variant: Literal["base", "sport"]
    before: Literal["A", "B", "C"]
    after: Literal["A", "B", "C"]


@trim_router.post("/compare-revisions")
def compare_revisions(request: ComparisonRequest):
    if request.before == request.after:
        raise HTTPException(422, "Select different revisions.")
    return compare(**request.model_dump())
