"""Standalone local entry point. The router can be mounted in the main app later."""
from typing import Literal

import httpx
from fastapi import APIRouter, FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from providers.ollama_provider import GenerationResult, OllamaProvider


class GenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    prompt: str = Field(min_length=1, max_length=8000)
    model: Literal["gemma2:2b", "gemma3:1b"] = "gemma2:2b"


router = APIRouter()


@router.get("/health")
def health():
    """API liveness only. Does not load a model or check Ollama."""
    return {"status": "ok"}


@router.post("/generate", response_model=GenerationResult)
def generate(request: GenerationRequest):
    """Use a synchronous route so blocking HTTP runs in FastAPI's thread pool."""
    try:
        return OllamaProvider(model=request.model).generate(request.prompt)
    except httpx.TimeoutException as exc:
        raise HTTPException(504, "Ollama timed out") from exc
    except httpx.ConnectError as exc:
        raise HTTPException(503, "Cannot connect to local Ollama") from exc
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise HTTPException(503, "Check the installed model with ollama list") from exc
        raise HTTPException(502, "Ollama returned an HTTP error") from exc
    except (httpx.HTTPError, ValueError, AttributeError, TypeError) as exc:
        raise HTTPException(502, "Invalid or incomplete Ollama response") from exc


app = FastAPI(title="Local generation")
app.include_router(router)
