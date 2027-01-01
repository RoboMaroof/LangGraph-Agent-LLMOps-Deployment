"""Paired 2x2 development diagnostic for approval selection. Offline Ollama only."""
import argparse
import json
from pathlib import Path
import random

import httpx
from evaluation.trim_notes import CASES, infer, rules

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
MODES = ("schema", "json", "examples_schema", "examples_json")


class Variant:
    """Change only the selected request fields. Reuse the original response checks."""
    def __init__(self, client, mode):
        self.client = client
        self.mode = mode

    def post(self, path, *, json):
        if self.mode.startswith("examples_"):
            json["prompt"] = EXAMPLES + json["prompt"]
        if self.mode.endswith("json"):
            json["format"] = "json"
        return self.client.post(path, json=json)


def score(rows):
    return dict(
        exact=sum(r["line"] == r["expected"] for r in rows),
        correct_release=sum(r["expected"] > 0 and r["line"] == r["expected"] for r in rows),
        missed_release=sum(r["expected"] > 0 and r["line"] == 0 for r in rows),
        wrong_line=sum(r["expected"] > 0 and r["line"] not in (0, None, r["expected"]) for r in rows),
        correct_withhold=sum(r["expected"] == r["line"] == 0 for r in rows),
        false_release=sum(r["expected"] == 0 and r["line"] not in (None, 0) for r in rows),
        invalid=sum(r["line"] is None for r in rows))


def run(client, model):
    rng = random.Random(17)
    results = {m: [] for m in MODES}
    for name, lines, gold in CASES:
        order = list(MODES)
        rng.shuffle(order)
        for mode in order:
            row = dict(case=name, expected=gold, rules=rules(lines))
            try:
                choice = infer(Variant(client, mode), lines, model)
            except (ValueError, KeyError, TypeError) as exc:
                choice = None
                row["error"] = type(exc).__name__
            row.update(line=choice, quote=lines[choice-1] if choice else None)
            results[mode].append(row)
    return dict(model=model, seed=17, summary={k: score(v) for k, v in results.items()}, rows=results)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists():
        p.error("Choose a new output directory")
    args.out.mkdir(parents=True)
    with httpx.Client(base_url="http://127.0.0.1:11434", trust_env=False, timeout=120) as client:
        for model in ("gemma2:2b", "gemma3:1b"):
            print("Running", model, flush=True)
            try:
                report = run(client, model)
            except httpx.HTTPError as exc:
                p.error(f"{exc}. Check ollama list and server availability.")
            with (args.out / (model.replace(":", "-") + ".json")).open("x") as f:
                json.dump(report, f, indent=2)
            for mode, stats in report["summary"].items():
                print(mode, stats, flush=True)
