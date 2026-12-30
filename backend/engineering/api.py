from contextlib import asynccontextmanager
from threading import Lock
from time import perf_counter
from uuid import uuid4
from datetime import datetime, timezone
import json
import logging
import os
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.local_api import router
from engineering.contracts import Question
from engineering.dispatch import execution_router
from engineering.review_api import review_router
from engineering.routing import preview_router
from engineering.trim_api import trim_router
from engineering.service import parse
from engineering.workflow import GraphAssistant, needs_search
from engineering.store import LocalStore


logger = logging.getLogger("uvicorn.error.ft17")


def create_app(factory=LocalStore, *, bypass_no_search=False, split_locks=None):
    if split_locks is None:
        split_locks = os.getenv("FT17_SPLIT_LOCKS") == "1"
    lock = Lock()

    @asynccontextmanager
    async def lifespan(app):
        store = factory()
        try:
            app.state.assistant = GraphAssistant(store, split_locks=True) if split_locks else GraphAssistant(store)
            if bypass_no_search:
                # A separate graph has no access to the encoder or database.
                app.state.no_search = GraphAssistant(None)
            yield
        finally:
            store.close()

    api = FastAPI(title="Engineering Knowledge Assistant", lifespan=lifespan)
    api.include_router(router)
    api.include_router(review_router)
    api.include_router(trim_router)
    api.include_router(preview_router)

    @api.middleware("http")
    async def trace_engineering(request, call_next):
        if request.method != "POST" or request.url.path not in ("/ask", "/assist"):
            return await call_next(request)
        start = perf_counter()
        record = {"event": "ft17." + request.url.path[1:], "trace_id": uuid4().hex,
                  "lock_mode": "split" if split_locks else "global",
                  "timestamp": datetime.now(timezone.utc).isoformat(), "status": 500}
        request.state.trace = record
        try:
            response = await call_next(request)
            record["status"] = response.status_code
        except Exception as exc:
            record["error_type"] = type(exc).__name__
            # Keep exception text and user input out of the local trace.
            response = JSONResponse({"detail": "Engineering request failed."}, status_code=500)
        finally:
            record["api_ms"] = round(1000 * (perf_counter() - start), 3)
            logger.info(json.dumps(record, separators=(",", ":")))
        response.headers["X-Trace-ID"] = record["trace_id"]
        return response

    @api.post("/ask")
    def ask(body: Question, request: Request):
        return run_ask(body, request.state.trace)

    def run_ask(body, trace):
        bypass = bypass_no_search and not needs_search(parse(body.question))
        trace["lock_bypassed"] = bypass
        if bypass:
            trace["lock_wait_ms"] = 0.0
            result = api.state.no_search.ask(body.question)
        elif split_locks:
            result = api.state.assistant.ask(body.question)
            trace["lock_wait_ms"] = round(sum(
                span.get("wait_ms", 0.0) for span in result["node_timings"]
            ), 3)
        else:
            start = perf_counter()
            with lock:
                trace["lock_wait_ms"] = round(1000 * (perf_counter() - start), 3)
                result = api.state.assistant.ask(body.question)
        result["lock_bypassed"] = bypass
        trace.update(action=result["action"], searches=result["graph_searches"],
                     evidence_count=len(result["evidence"]), graph_ms=result["elapsed_ms"],
                     nodes=result["node_timings"])
        result.update(trace_id=trace["trace_id"], lock_wait_ms=trace["lock_wait_ms"])
        return result

    api.include_router(execution_router(run_ask))
    return api


app = create_app()
