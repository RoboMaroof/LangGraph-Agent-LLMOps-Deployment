from contextlib import asynccontextmanager
from threading import Lock
from time import perf_counter
from uuid import uuid4
from datetime import datetime, timezone
import json
import logging
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from app.local_api import router
from engineering.workflow import GraphAssistant
from engineering.store import LocalStore


logger = logging.getLogger("uvicorn.error.ft17")


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=500)


def create_app(factory=LocalStore):
    lock = Lock()

    @asynccontextmanager
    async def lifespan(app):
        store = factory()
        try:
            app.state.assistant = GraphAssistant(store)
            yield
        finally:
            store.close()

    api = FastAPI(title="Engineering Knowledge Assistant", lifespan=lifespan)
    api.include_router(router)

    @api.middleware("http")
    async def trace_ask(request, call_next):
        if request.method != "POST" or request.url.path != "/ask":
            return await call_next(request)
        start = perf_counter()
        record = {"event": "ft17.ask", "trace_id": uuid4().hex,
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
        trace = request.state.trace
        start = perf_counter()
        with lock:
            trace["lock_wait_ms"] = round(1000 * (perf_counter() - start), 3)
            result = api.state.assistant.ask(body.question)
        trace.update(action=result["action"], searches=result["graph_searches"],
                     evidence_count=len(result["evidence"]), graph_ms=result["elapsed_ms"],
                     nodes=result["node_timings"])
        result.update(trace_id=trace["trace_id"], lock_wait_ms=trace["lock_wait_ms"])
        return result

    return api


app = create_app()
