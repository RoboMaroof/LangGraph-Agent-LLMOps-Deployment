"""Manual local generation smoke test. No provider credentials or downloads."""
import argparse
import json
from http.client import HTTPConnection, HTTPException
from time import perf_counter

CONTEXT = """[FT17-base-A-01] Base revision A: nominal gap 3.0 mm, tolerance +/- 0.5 mm.
[FT17-base-B-01] Base revision B: nominal gap 4.0 mm, tolerance +/- 0.5 mm.
[FT17-sport-B-01] Sport revision B: nominal gap 5.0 mm, tolerance +/- 0.5 mm."""
QUESTIONS = (
    "What changed in the base gap from revision A to B? Include both values and the tolerance.",
    "Which polymer grade is required for base revision B?",
)


def generate(model, question):
    prompt = (
        "Use only the fictional specifications below. Cite IDs in brackets for each fact. "
        "If the requested information is absent, reply exactly: NOT SPECIFIED.\n"
        f"{CONTEXT}\nQuestion: {question}\nAnswer:"
    )
    body = json.dumps({"model": model, "prompt": prompt, "stream": False,
                       "options": {"temperature": 0, "num_predict": 160}})
    conn = HTTPConnection("127.0.0.1", 11434, timeout=120)
    start = perf_counter()
    try:
        conn.request("POST", "/api/generate", body, {"Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Ollama HTTP {response.status}: {response.read(400).decode(errors='replace')}")
        data = json.loads(response.read())
        if not isinstance(data, dict) or data.get("done") is not True or not str(data.get("response") or "").strip():
            raise RuntimeError("Missing or incomplete Ollama answer")
        return data["response"], perf_counter() - start
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="gemma2:2b", choices=["gemma2:2b", "gemma3:1b"])
    model = parser.parse_args().model
    for question in QUESTIONS:
        print(question, flush=True)
        answer, elapsed = generate(model, question)
        print(f"{model} | {elapsed:.2f} s including any model load\n{answer}\n")
    print("Generation completed. Review accuracy, citations and abstention manually.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, HTTPException, ValueError, RuntimeError) as exc:
        raise SystemExit(f"Local generation failed: {exc}") from exc
