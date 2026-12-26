"""Matched train and validation losses for the saved pilot. No weight updates or test split access."""
import argparse
import json
import math
from pathlib import Path
from statistics import fmean

from evaluation import plan_format as fmt, plan_replay as replay


def aggregate(rows):
    if not rows or any(r["tokens"] <= 0 or not math.isfinite(r["loss"]) or r["loss"] < 0
                       for r in rows):
        raise ValueError("Expected finite losses and supervised tokens")
    tokens = sum(r["tokens"] for r in rows)
    return dict(n=len(rows), tokens=tokens, example_mean=fmean(r["loss"] for r in rows),
                token_mean=sum(r["loss"] * r["tokens"] for r in rows) / tokens)


def measure(model, tok, spec, rows, dtype):
    import torch
    model.eval()
    values = []
    with torch.inference_mode(), torch.autocast("cuda", dtype=dtype):
        for i, row in enumerate(rows, 1):
            ids, labels = fmt.encode(tok, spec, row)
            if len(ids) > 768 or labels[0] != -100:
                raise ValueError("Unexpected input length or loss mask")
            loss = model(input_ids=torch.tensor([ids], device="cuda:0"),
                         labels=torch.tensor([labels], device="cuda:0"), use_cache=False).loss.item()
            values.append(dict(id=i, action=row["target"]["name"], loss=loss,
                               tokens=sum(x != -100 for x in labels[1:])))
    actions = sorted({r["action"] for r in values})
    return dict(overall=aggregate(values), rows=values,
                by_action={a: aggregate([r for r in values if r["action"] == a]) for a in actions})


def paired(measure_split):
    result = {}
    for split in ("train", "validation"):
        result[split] = measure_split(split)
        print(split, result[split]["overall"], flush=True)
    result["validation_minus_train"] = {
        k: result["validation"]["overall"][k] - result["train"]["overall"][k]
        for k in ("example_mean", "token_mean")}
    return result


def verify(saved, digest):
    if saved["reproduced"] is not True or saved["adapter_sha256"] != digest:
        raise ValueError("Expected the previously reproduced adapter")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("dataset", type=Path)
    p.add_argument("report", type=Path)
    p.add_argument("--format-report", type=Path, required=True)
    p.add_argument("--replay", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.out.exists():
        raise FileExistsError(args.out)
    spec, groups = fmt.load_data(args.dataset)
    pilot = json.loads(args.report.read_text())
    replay.audit(pilot, groups["validation"])
    saved = json.loads(args.replay.read_text())
    for phase in ("before", "after"):
        if saved[phase]["validation"] != pilot[phase]:
            raise ValueError("Replay and pilot differ")
    weights = args.report.with_suffix(".adapter") / "adapter_model.safetensors"
    verify(saved, fmt.sha256(weights.read_bytes()).hexdigest())
    model, tok, dtype, result = replay.load_adapter(args, pilot)
    verify(saved, result["adapter_sha256"])
    result.update(model=pilot["model"], revision=pilot["revision"], manifest=pilot["manifest"],
                  versions=pilot["versions"], dtype=str(dtype))

    def run(split):
        return measure(model, tok, spec, groups[split], dtype)

    with model.disable_adapter():
        print("Base", flush=True)
        result["base"] = paired(run)
    print("One epoch", flush=True)
    result["pilot"] = paired(run)
    for phase in ("base", "pilot"):
        print(phase, "validation minus train", result[phase]["validation_minus_train"])
    with args.out.open("x") as f:
        json.dump(result, f, indent=2, allow_nan=False)


if __name__ == "__main__":
    main()
