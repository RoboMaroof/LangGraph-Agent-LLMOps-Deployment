from dataclasses import dataclass
from time import perf_counter

import httpx


@dataclass(frozen=True)
class GenerationResult:
    text: str
    model: str
    latency_s: float
    input_tokens: int | None
    output_tokens: int | None
    load_duration_s: float | None
    tokens_per_second: float | None


class OllamaProvider:
    def __init__(
        self,
        model: str = "gemma2:2b",
        base_url: str = "http://127.0.0.1:11434",
        temperature: float = 0.0,
        timeout: float = 120.0,
    ):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.temperature = temperature
        self.timeout = timeout

    def generate(self, prompt: str) -> GenerationResult:
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": self.temperature,
                "num_predict": 256,
            },
        }

        start = perf_counter()

        response = httpx.post(
            f"{self.base_url}/api/generate",
            json=payload,
            timeout=self.timeout,
            trust_env=False,
        )

        response.raise_for_status()
        data = response.json()

        latency = perf_counter() - start

        if not data.get("done") or not data.get("response", "").strip():
            raise ValueError("Incomplete Ollama response")

        output_tokens = data.get("eval_count")
        eval_duration = data.get("eval_duration")
        load_duration = data.get("load_duration")

        tokens_per_second = (
            output_tokens / (eval_duration / 1e9)
            if output_tokens is not None and eval_duration
            else None
        )

        return GenerationResult(
            text=data["response"].strip(),
            model=self.model,
            latency_s=latency,
            input_tokens=data.get("prompt_eval_count"),
            output_tokens=output_tokens,
            load_duration_s=(
                load_duration / 1e9
                if load_duration is not None
                else None
            ),
            tokens_per_second=tokens_per_second,
        )