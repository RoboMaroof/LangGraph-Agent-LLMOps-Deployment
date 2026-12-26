"""Paired position and repeatability diagnostic on the original 12 cases."""
import argparse
import json
from pathlib import Path
import random

import httpx
from evaluation.trim_notes import CASES, infer
from evaluation.trim_notes_ablation import Variant, score

ARMS = ("original", "rotated", "repeat")
MODES = {"gemma2:2b": "schema", "gemma3:1b": "examples_schema"}


def mapping(n, arm):
    order = list(range(1, n+1))
    return order[1:] + order[:1] if arm == "rotated" else order


def canonical(choice, order):
    return order[choice-1] if choice else choice


def compare(rows, arm):
    left, right = rows["original"], rows[arm]
    pairs = list(zip(left, right, strict=True))
    valid = [(a, b) for a, b in pairs if None not in (a["line"], b["line"])]
    selected = [(a, b) for a, b in valid if a["line"] and b["line"]]
    return dict(valid_pairs=len(valid), both_selected=len(selected),
                both_withheld=sum(a["line"] == b["line"] == 0 for a, b in valid),
                switched_selection=sum(bool(a["line"]) != bool(b["line"]) for a, b in valid),
                same_source=sum(a["line"] == b["line"] for a, b in selected),
                same_position=sum(a["display"] == b["display"] for a, b in selected),
                changed_cases=[a["case"] for a, b in valid if a["line"] != b["line"]])


def run(client, model, *, mode=None):
    if mode is None:
        mode = MODES[model]
    rng = random.Random(17)
    rows = {arm: [] for arm in ARMS}
    wrapped = Variant(client, mode)
    for name, lines, expected in CASES:
        # Keep original first and vary whether the repeat precedes the rotation.
        tail = list(ARMS[1:])
        rng.shuffle(tail)
        for arm in ["original", *tail]:
            order = mapping(len(lines), arm)
            prompt_lines = [lines[i-1] for i in order]
            try:
                display = infer(wrapped, prompt_lines, model)
            except (ValueError, KeyError, TypeError):
                display = None
            line = canonical(display, order)
            rows[arm].append(dict(case=name, expected=expected, order=order,
                                  display=display, line=line, quote=lines[line-1] if line else None))
    return dict(model=model, mode=mode, seed=17,
                scores={k: score(v) for k, v in rows.items()},
                paired={k: compare(rows, k) for k in ARMS[1:]}, rows=rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists():
        p.error("Choose a fresh directory")
    args.out.mkdir(parents=True)
    with httpx.Client(base_url="http://127.0.0.1:11434", trust_env=False, timeout=120) as c:
        for model in MODES:
            print("Running", model, MODES[model], flush=True)
            try:
                result = run(c, model)
            except httpx.HTTPError as exc:
                p.error(str(exc))
            with (args.out / (model.replace(":", "-") + ".json")).open("x") as f:
                json.dump(result, f, indent=2)
            print(result["scores"])
            print(result["paired"])
