"""Epoch evaluation and adapter selection. No generated tool is executed."""
import json
import math
import random

from evaluation import plan_format, plan_loss, plan_memorize, plan_pilot, plan_tracking


def prepare(groups, encoded, args, result):
    quick = args.integration
    train = groups["train"]
    val = groups["validation"]
    sizes = plan_format.SIZES[result.get("manifest", plan_format.MANIFEST)]
    if (len(train), len(val)) != sizes or len(encoded) != len(train):
        raise ValueError("Expected the selected pinned split")
    if quick:
        train = plan_memorize.select(train)
        val = [next(r for r in val if r["target"]["name"] == a)
               for a in plan_pilot.TOOLS + plan_pilot.STOPS]
    indices = [groups["train"].index(row) for row in train]
    if len(set(indices)) != len(indices):
        raise ValueError("Duplicate training rows")
    orders = []
    for i in range(2 if quick else args.epochs):
        order = indices.copy()
        random.Random(17 + i).shuffle(order)
        orders.append(order)
    root = args.out.with_suffix(".epochs")
    root.mkdir(exist_ok=False)
    result.update(mode="integration" if quick else "epochs", epoch_orders=orders,
                  history=[], training_n=len(train), validation_n=len(val),
                  patience=None if quick else args.patience, directory=str(root),
                  learning_rate=5e-5, rank=8, seed=17)
    batch = [encoded[i] for order in orders for i in order]
    return root, {"train": train, "validation": val}, batch


def decide(history, patience):
    if not history:
        raise ValueError("Base evaluation required")
    losses = [p["validation_loss_example_mean"] for p in history]
    if not all(math.isfinite(x) and x >= 0 for x in losses):
        raise ValueError("Invalid validation loss")
    lowest = losses.index(min(losses))
    best = max(range(len(history)), key=lambda i: (
        history[i]["validation_exact"], -history[i]["validation_unnecessary_count"],
        -losses[i]))
    stale = len(history) - 1 - lowest
    return dict(best_epoch=best, lowest_loss_epoch=lowest, stale=stale,
                stop=stale >= patience)


def evaluate(model, tok, spec, splits, dtype):
    metrics = {}
    reports = {}
    model.eval()
    for split, rows in splits.items():
        loss = plan_loss.measure(model, tok, spec, rows, dtype)
        generated = plan_pilot.evaluate(model, tok, spec, rows, dtype)
        reports[split] = dict(loss=loss, generated=generated)
        for key in ("example_mean", "token_mean"):
            metrics[split + "_loss_" + key] = loss["overall"][key]
        metrics.update(plan_tracking.generated(generated["rows"], split + "_"))
        metrics[split + "_false_stop_count"] = sum(
            r["gold"]["name"] in plan_pilot.TOOLS and
            (r["prediction"] or {}).get("name") in plan_pilot.STOPS for r in generated["rows"])
    return metrics, reports


def checkpoint(torch, model, tok, spec, splits, dtype, root, result, log, step):
    epoch = len(result["history"])
    directory = root / f"epoch-{epoch:02d}"
    directory.mkdir(exist_ok=False)
    result["stage"] = "epoch_save"
    if epoch:
        model.save_pretrained(str(directory), safe_serialization=True, save_embedding_layers=False)
        if not (directory / "adapter_model.safetensors").stat().st_size:
            raise ValueError("Empty adapter")
    result["stage"] = "epoch_evaluation"
    with torch.random.fork_rng(devices=[0]):
        try:
            metrics, reports = evaluate(model, tok, spec, splits, dtype)
        finally:
            model.train()
    metrics.update(epoch=epoch, peak_allocated_mib=torch.cuda.max_memory_allocated(0)/2**20,
                   peak_reserved_mib=torch.cuda.max_memory_reserved(0)/2**20)
    result["history"].append(dict(step=step, **metrics))
    stop = False
    if result["mode"] == "epochs":
        decision = decide(result["history"], result["patience"])
        best = decision["best_epoch"]
        decision["selected"] = f"epoch-{best:02d}" if best else "base"
        result["selection"] = decision
        stop = decision["stop"]
        metrics.update(best_epoch=best, stale_epochs=decision["stale"])
    with (directory / "scores.json").open("x") as f:
        json.dump(dict(step=step, metrics=metrics, splits=reports), f, allow_nan=False)
    tmp = root / "progress.tmp"
    tmp.write_text(json.dumps(result, indent=2, allow_nan=False))
    tmp.replace(root / "progress.json")
    print("Epoch", epoch, "step", step, metrics, flush=True)
    if log:
        log(step, metrics)
    return stop
