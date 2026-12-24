from contextlib import asynccontextmanager
from threading import Lock
from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict, Field

from app.local_api import router
from engineering.workflow import GraphAssistant
from engineering.store import LocalStore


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

    @api.post("/ask")
    def ask(body: Question):
        with lock:
            return api.state.assistant.ask(body.question)

    return api


app = create_app()
