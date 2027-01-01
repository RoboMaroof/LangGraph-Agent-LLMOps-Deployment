"""Qwen paired diagnostics. Reuse the FT17 position protocol for both prompts."""
import argparse
import json
from pathlib import Path

import httpx
from evaluation import trim_notes_position as protocol

MODEL = "qwen2.5:3b-instruct"


def stability(rows):
    original, rotated, repeat = (rows[k] for k in protocol.ARMS)
    counts = dict(positive=0, correct_both_orders=0, negative=0, withheld_both_orders=0,
                  invalid_pairs=0, repeat_changes=0)
    for a, b, c in zip(original, rotated, repeat, strict=True):
        if any((r["case"], r["expected"]) != (a["case"], a["expected"]) for r in (b, c)):
            raise ValueError("Misaligned cases")
        gold = a["expected"]
        counts["positive" if gold else "negative"] += 1
        if a["line"] is None or b["line"] is None:
            counts["invalid_pairs"] += 1
        elif a["line"] == b["line"] == gold:
            counts["correct_both_orders" if gold else "withheld_both_orders"] += 1
        counts["repeat_changes"] += int(a["line"] != c["line"])
    return counts


def evaluate(client, mode):
    report = protocol.run(client, MODEL, mode=mode)
    report["stability"] = stability(report["rows"])
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Use a fresh output directory")
    with httpx.Client(base_url="http://127.0.0.1:11434", trust_env=False, timeout=120) as client:
        try:
            tags = client.get("/api/tags")
            tags.raise_for_status()
            tag = next((m for m in tags.json()["models"] if m["name"] == MODEL), None)
            if tag is None:
                parser.error(f"Missing model. Run ollama pull {MODEL}")
            args.out.mkdir(parents=True)
            for mode in ("schema", "examples_schema"):
                print("Running", MODEL, mode, flush=True)
                result = evaluate(client, mode)
                result["model_digest"] = tag.get("digest")
                with (args.out / (mode + ".json")).open("x", encoding="utf8") as f:
                    json.dump(result, f, indent=2)
                for key in ("scores", "paired", "stability"):
                    print(key, result[key])
        except httpx.HTTPError as exc:
            parser.error(str(exc))
