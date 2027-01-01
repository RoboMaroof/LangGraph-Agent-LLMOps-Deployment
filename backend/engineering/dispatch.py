"""Route an original request to at most one existing engineering capability."""
from time import perf_counter
from typing import TypedDict

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from engineering.review_api import run_review
from engineering.routing import Preview, TOOLS, preview
from engineering.trim_api import compare_revisions, trim_evidence


class State(TypedDict, total=False):
    question: str
    trace_id: str
    decision: dict
    result: dict
    status_code: int


def build(run_ask):
    def route(state):
        return {"decision": preview(state["question"])}

    def ask(state):
        body = TOOLS["ask"][1].model_validate(state["decision"]["arguments"], strict=True)
        return {"result": run_ask(body, {"trace_id": state["trace_id"]})}

    def review(state):
        # Previews omit private note lines. Rebuild the snapshot from this request.
        body = TOOLS["review"][1].model_validate(
            {"lines": state["question"].splitlines()[1:]}, strict=True)
        result, status = run_review(body)
        return {"result": result, "status_code": status}

    def compare(state):
        body = TOOLS["compare"][1].model_validate(state["decision"]["arguments"], strict=True)
        return {"result": compare_revisions(body)}

    def evidence(state):
        body = TOOLS["evidence"][1].model_validate(state["decision"]["arguments"], strict=True)
        return {"result": trim_evidence(body)}

    graph = StateGraph(State)
    graph.add_node("route", route)
    graph.add_edge(START, "route")
    paths = {"clarify": END, "unsupported": END}
    for node in (ask, compare, evidence, review):
        action = node.__name__
        graph.add_node(action, node)
        graph.add_edge(action, END)
        paths[action] = action
    graph.add_conditional_edges("route", lambda s: s["decision"]["action"], paths)
    return graph.compile()


def execution_router(run_ask):
    workflow = build(run_ask)
    router = APIRouter()

    @router.post("/assist")
    def assist(body: Preview, request: Request):
        started = perf_counter()
        trace = request.state.trace
        trace_id = trace["trace_id"]
        headers = {"Cache-Control": "no-store", "X-Trace-ID": trace_id}
        try:
            with tracing_context(enabled=False):
                state = workflow.invoke({"question": body.question, "trace_id": trace_id})
            decision = state["decision"]
            action = decision["action"]
            executed = "result" in state
            # Explicit allowlist. Never log questions, model text, arguments or evidence.
            trace.update(action=action, executed=executed)
            result = state.get("result") or {}
            if action == "ask":
                trace.update(lock_wait_ms=result["lock_wait_ms"], nodes=result["node_timings"],
                             graph_ms=result["elapsed_ms"], searches=result["graph_searches"],
                             evidence_count=len(result["evidence"]))
            elif action == "review":
                trace["model_ms"] = [c["elapsed_ms"] for c in result.get("checks", [])]
                trace["review_reason"] = result["reason"]
            response = dict(trace_id=trace_id, action=action, executed=executed,
                            steps=["route", action] if executed else ["route"],
                            elapsed_ms=round(1000 * (perf_counter() - started), 2),
                            result=state.get("result"), reason=decision.get("reason"))
            return JSONResponse(response, status_code=state.get("status_code", 200), headers=headers)
        except Exception as exc:
            trace["error_type"] = type(exc).__name__
            # Never include raw note text, local paths or model errors in a failure.
            return JSONResponse({"trace_id": trace_id, "detail": "Engineering request failed."},
                                status_code=500, headers=headers)

    return router
