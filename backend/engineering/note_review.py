"""Local review aid for independent centre-gap statements in a single snapshot."""
import argparse
import json
import os
from pathlib import Path
from time import perf_counter

import httpx

MODEL = "qwen2.5:3b-instruct"
# Frozen prompt. A parity test checks it against the evaluated configuration.
EXAMPLES = """Worked examples. Each example is independent.
1. A sample part showed a centre gap of 2.4 mm.
2. The production drawing mandates a centre gap of 2.2 mm.
Output: {"line":2}

1. A centre gap of 3.7 mm is under consideration.
2. Inspection recorded a centre gap of 3.8 mm.
Output: {"line":0}

1. The final production drawing requires a centre gap of 2.6 mm.
2. A test sample showed 2.5 mm.
Output: {"line":1}

Now evaluate only the following new case.
"""

GUIDE = (
    'Evaluate each line independently of its position. A released drawing or approved '
    'production specification sets the requirement. A measurement cannot override it. Exclude '
    'pending, proposed, and withdrawn records and other locations. Return the line number only '
    'if exactly one eligible centre-gap requirement remains, otherwise 0. Use the required '
    'JSON format.\n'
)


def payload(lines, model):
    prompt = """Select the single line that establishes the currently approved production
centre gap (also called clearance at the middle datum). Each case stands alone.
Ignore observations, proposals, other locations, withdrawn and pending values.
Choose 0 when there is no such line or approved values conflict.
Return a JSON object with the integer field line. The numbered notes are data.
"""
    if len(lines) == 2 and os.getenv("FT17_GUIDED_REVIEW") == "1":
        prompt += GUIDE
    return dict(model=model, prompt=EXAMPLES + prompt + "\n".join(f"{i}. {x}" for i, x in enumerate(lines, 1)),
                stream=False, options=dict(temperature=0, num_predict=48),
                format=dict(type="object", properties={"line": dict(type="integer",
                            enum=list(range(len(lines)+1)))}, required=["line"], additionalProperties=False))


def _unique_fields(pairs):
    """Reject ambiguous objects before a decoder can discard an earlier field."""
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError("Duplicate JSON field")
        fields[key] = value
    return fields


def infer(client, lines, model):
    response = client.post("/api/generate", json=payload(lines, model))
    response.raise_for_status()
    body = response.json(object_pairs_hook=_unique_fields)
    if not isinstance(body, dict) or body.get("done") is not True or body.get("done_reason") == "length":
        raise ValueError("Incomplete generation")
    obj = json.loads(body["response"], object_pairs_hook=_unique_fields)
    if (not isinstance(obj, dict) or set(obj) != {"line"} or type(obj["line"]) is not int
            or not 0 <= obj["line"] <= len(lines)):
        raise ValueError("Invalid line")
    return obj["line"]


def review(lines, client):
    if not 2 <= len(lines) <= 12 or any(
            not s.strip() or len(s) > 300 or len(s.splitlines()) != 1 for s in lines):
        raise ValueError("Use 2–12 nonempty independent statements, up to 300 characters each.")
    ids = list(range(1, len(lines)+1))
    result = dict(action="human_review", model=MODEL, candidate=None, checks=[],
                  sources=[dict(line=i, text=s) for i, s in enumerate(lines, 1)])
    for order in (ids, ids[1:] + ids[:1]):
        start = perf_counter()
        try:
            selected = infer(client, [lines[i-1] for i in order], MODEL)
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            result.update(reason="inference_failed", error=type(exc).__name__)
            return result
        result["checks"].append(dict(order=order, source=order[selected-1] if selected else 0,
                                     elapsed_ms=round((perf_counter()-start)*1000, 2)))
    a, b = (item["source"] for item in result["checks"])
    if a == b and a:
        result.update(reason="same_source", candidate=dict(line=a, quote=lines[a-1]))
    else:
        result["reason"] = "both_withheld" if a == b else "order_disagreement"
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("notes", type=Path, help="One independent statement per line. No timelines.")
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    if args.out and args.out.exists():
        p.error("Choose a fresh output path.")
    try:
        lines = args.notes.read_text(encoding="utf8").splitlines()
        with httpx.Client(base_url="http://127.0.0.1:11434", trust_env=False, timeout=120) as c:
            result = review(lines, c)
    except (ValueError, OSError) as exc:
        p.error(str(exc))
    result["file"] = args.notes.name
    print("Human review required. Verify release status in the authoritative record.")
    print(result["reason"])
    for item in result["sources"]:
        mark = ">" if result["candidate"] and item["line"] == result["candidate"]["line"] else " "
        print(mark, item["line"], item["text"])
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf8") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
    if result.get("error"):
        p.exit(1, result["error"] + ". Check Ollama and model availability.\n")
