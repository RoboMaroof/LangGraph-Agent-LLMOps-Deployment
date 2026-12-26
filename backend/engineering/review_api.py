"""Independent snapshots only. This graph cannot change the FT17 index."""
import re
from typing import TypedDict
from uuid import uuid4

import httpx
from fastapi import APIRouter
from fastapi.responses import JSONResponse
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict, Field, field_validator

from engineering.note_review import review


class Snapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    lines: list[str] = Field(min_length=2, max_length=12)

    @field_validator("lines")
    @classmethod
    def validate_lines(cls, lines):
        if any(not s.strip() or len(s) > 300 or s.splitlines() != [s] for s in lines):
            raise ValueError("Each statement must be a single nonempty line of at most 300 characters.")
        return lines


class State(TypedDict, total=False):
    lines: list[str]
    flagged: list[int]
    result: dict


# Conservative cue screen. Two mentions may refer to the same value.
CUE = re.compile(r"\b(?:released|approved|signed|mandates?|requires?|specifies)\b", re.I)


def screen(state):
    return {"flagged": [i for i, s in enumerate(state["lines"], 1) if CUE.search(s)]}


def escalate(state):
    sources = [dict(line=i, text=s) for i, s in enumerate(state["lines"], 1)]
    return {"result": dict(action="human_review", reason="multiple_claims", model=None,
                           sources=sources, candidate=None, checks=[])}


def check_orders(state):
    with httpx.Client(base_url="http://127.0.0.1:11434", trust_env=False, timeout=120) as client:
        return {"result": review(state["lines"], client)}


builder = StateGraph(State)
builder.add_node("screen", screen)
builder.add_node("escalate", escalate)
builder.add_node("check_orders", check_orders)
builder.add_edge(START, "screen")
builder.add_conditional_edges("screen", lambda s: len(s["flagged"]) >= 2,
                              {True: "escalate", False: "check_orders"})
builder.add_edge("escalate", END)
builder.add_edge("check_orders", END)
workflow = builder.compile()
review_router = APIRouter()


@review_router.post("/review-notes")
def review_notes(snapshot: Snapshot):
    with tracing_context(enabled=False):
        state = workflow.invoke({"lines": snapshot.lines})
    result = dict(state["result"], flagged_lines=state["flagged"], trace_id=uuid4().hex)
    return JSONResponse(result, status_code=503 if result["reason"] == "inference_failed" else 200,
                        headers={"Cache-Control": "no-store"})
