"""Portable QLoRA feasibility probe. Default mode never loads model weights."""
import argparse
import json
from importlib.metadata import version
from pathlib import Path
from time import perf_counter

from evaluation import plan_format as fmt

REV = "aa8e72537993ba99e69dfaafa59ed015b17504d1"
LIMIT = 768
ACCUM = 8
STEPS = 2


def verify(report, digest=fmt.MANIFEST):
    if (report["model"], report["revision"], report["manifest_sha256"]) != (
            fmt.MODEL, REV, digest) or digest not in fmt.SIZES:
        raise ValueError("Wrong model, revision or dataset")
    for name, n in zip(("train", "validation"), fmt.SIZES[digest]):
        group = report[name]
        if group["n"] != n or group["tokens"]["max"] > LIMIT:
            raise ValueError("Unexpected example count or sequence length")


def schedule(encoded):
    if len(encoded) < ACCUM * STEPS:
        raise ValueError("Too few examples")
    for ids, labels in encoded:
        if len(ids) != len(labels) or len(ids) > LIMIT or not ids:
            raise ValueError("Bad sequence length")
        if labels[0] != -100 or labels[-1] == -100:
            raise ValueError("Invalid loss mask")
    return sorted(encoded, key=lambda pair: -len(pair[0]))[:ACCUM * STEPS]


def run(args, result, log=None):
    result["stage"] = "dataset"
    report = json.loads(args.format_report.read_text())
    verify(report, result["manifest"])
    spec, groups = fmt.load_data(args.dataset, result["manifest"])
    result["stage"] = "environment"
    import torch
    import bitsandbytes as bnb
    from transformers import AutoModelForCausalLM, BitsAndBytesConfig, Qwen2TokenizerFast
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    result["versions"] = {p: version(p) for p in
                          ("torch", "transformers", "peft", "accelerate", "bitsandbytes")}
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA unavailable in this environment")
    torch.manual_seed(17)
    gpu = torch.device("cuda:0")
    dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
    result.update(gpu=torch.cuda.get_device_name(0), cuda=torch.version.cuda,
                  dtype=str(dtype), initial_free_mib=torch.cuda.mem_get_info(0)[0] // 2**20)
    result["stage"] = "4bit_kernel"
    # Exercise CUDA quantisation before requesting the model.
    inp = torch.randn(128, 128, device=gpu, dtype=dtype)
    packed, state = bnb.functional.quantize_4bit(inp, quant_type="nf4", compress_statistics=True)
    restored = bnb.functional.dequantize_4bit(packed, state)
    if restored.shape != inp.shape or not torch.isfinite(restored).all().item():
        raise RuntimeError("NF4 kernel check failed")
    del packed, state, inp, restored
    result["stage"] = "tokenizer"
    from huggingface_hub import hf_hub_download
    for name in ("tokenizer_config.json", "tokenizer.json"):
        path = Path(hf_hub_download(fmt.MODEL, name, revision=REV))
        if fmt.sha256(path.read_bytes()).hexdigest() != report["tokenizer_files"][name]:
            raise ValueError("Tokenizer changed")
    tok = Qwen2TokenizerFast.from_pretrained(str(path.parent), local_files_only=True)
    encoded = [fmt.encode(tok, spec, row) for row in groups["train"]]
    batch = schedule(encoded)
    result["lengths"] = [len(ids) for ids, _ in batch]
    if result["lengths"][0] != report["train"]["tokens"]["max"]:
        raise ValueError("Token length drift")
    if args.pilot:
        from evaluation import plan_pilot as pilot
        result["order"] = pilot.order(len(encoded), ACCUM)
        batch = [encoded[i] for i in result["order"]]
        result["lengths"] = [len(ids) for ids, _ in batch]
    if args.memorize:
        from evaluation import plan_memorize as mem, plan_pilot as pilot
        sample = mem.select(groups["train"])
        if len(sample) != ACCUM:
            raise ValueError("Expected one complete optimizer batch")
        points = mem.milestones(args.curve)
        batch = [fmt.encode(tok, spec, row) for row in sample] * points[-1]
        if args.curve:
            result.update(curve=[], intermediate={})
        result.update(sample_ids=mem.IDS, lengths=[len(ids) for ids, _ in batch[:ACCUM]],
                      split="train", learning_rate=5e-5)
    multi = args.integration or args.epochs is not None
    if multi:
        from evaluation import plan_epochs as epochs
        root, splits, batch = epochs.prepare(groups, encoded, args, result)
        result["lengths"] = [len(ids) for ids, _ in batch]
        steps_per_epoch = len(splits["train"]) // ACCUM
    if not (args.smoke or args.pilot or args.memorize or multi):
        result["status"] = "preflight_passed"
        return
    result["stage"] = "load"
    torch.cuda.reset_peak_memory_stats()
    quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                               bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=dtype)
    model = AutoModelForCausalLM.from_pretrained(
        fmt.MODEL, revision=REV, device_map={"": 0}, torch_dtype=dtype,
        use_safetensors=True, quantization_config=quant, attn_implementation="sdpa")
    result["stage"] = "adapter"
    model.config.use_cache = False
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True,
                                            gradient_checkpointing_kwargs={"use_reentrant": False})
    config = LoraConfig(task_type="CAUSAL_LM", r=8, lora_alpha=16, lora_dropout=0.05,
                        target_modules=["q_proj", "v_proj"], bias="none")
    model = get_peft_model(model, config)
    model.train()
    params = [(n, p) for n, p in model.named_parameters() if p.requires_grad]
    if not params or any("lora_" not in n for n, _ in params):
        raise RuntimeError("Unexpected trainable parameters")
    weights = [p for _, p in params]
    result["trainable"] = sum(p.numel() for p in weights)
    if args.pilot or args.memorize:
        evaluation_rows = sample if args.memorize else groups["validation"]
        result["stage"] = "baseline"
        with model.disable_adapter():
            result["before"] = pilot.evaluate(model, tok, spec, evaluation_rows, dtype)
            if log:
                from evaluation import plan_live
                result["base_metrics"] = plan_live.measure(
                    log, 0, result["before"], model, tok, spec, groups, dtype)
        if args.curve:
            result["curve"].append(mem.record(0, result["before"]))
        print("Before", result["before"]["scores"], flush=True)
        model.train()
        torch.cuda.empty_cache()
    if multi:
        with model.disable_adapter():
            epochs.checkpoint(torch, model, tok, spec, splits, dtype, root, result, log, 0)
        model.train()
        torch.cuda.empty_cache()
    opt = torch.optim.AdamW(weights, lr=5e-5, weight_decay=0.0)
    scaler = torch.amp.GradScaler("cuda", enabled=dtype == torch.float16, init_scale=128)
    probe = next(p for n, p in params if "lora_B" in n)
    result["updates"] = []
    for step in range(len(batch) // ACCUM):
        opt.zero_grad(set_to_none=True)
        previous = probe.detach().clone()
        start = perf_counter()
        losses = []
        for ids, labels in batch[step*ACCUM:(step+1)*ACCUM]:
            result["stage"] = "forward"
            with torch.autocast("cuda", dtype=dtype):
                loss = model(input_ids=torch.tensor([ids], device=gpu),
                             labels=torch.tensor([labels], device=gpu)).loss
            if not torch.isfinite(loss).item():
                raise RuntimeError("Non-finite loss")
            losses.append(loss.item())
            result["stage"] = "backward"
            scaler.scale(loss / ACCUM).backward()
            del loss
        result["stage"] = "optimizer"
        scaler.unscale_(opt)
        norm = torch.nn.utils.clip_grad_norm_(weights, 1.0, error_if_nonfinite=True)
        scaler.step(opt)
        scaler.update()
        delta = (probe.detach() - previous).abs().max()
        if not torch.isfinite(delta).item() or delta.item() == 0:
            raise RuntimeError("Adapter update missing or non-finite")
        torch.cuda.synchronize()
        result["updates"].append(dict(step=step+1, loss=sum(losses)/ACCUM,
                                      grad_norm=norm.item(), max_delta=delta.item(),
                                      seconds=round(perf_counter()-start, 3)))
        if log:
            update = result["updates"][-1]
            log(step + 1, {"fit_" + key: update[key] for key in ("loss", "grad_norm", "seconds")})
        if args.memorize:
            result["updates"][-1]["example_losses"] = losses
        if args.pilot or args.memorize or multi:
            print("Update", result["updates"][-1], flush=True)
        if multi and (step + 1) % steps_per_epoch == 0:
            opt.zero_grad(set_to_none=True)
            torch.cuda.empty_cache()
            if epochs.checkpoint(torch, model, tok, spec, splits, dtype, root, result, log, step + 1):
                break
            torch.cuda.empty_cache()
        if args.curve and step + 1 in points[:-1]:
            opt.zero_grad(set_to_none=True)
            torch.cuda.empty_cache()
            result["stage"] = "intermediate_generation"
            report = mem.intermediate(torch, model, lambda: pilot.evaluate(model, tok, spec, sample, dtype))
            result["intermediate"][str(step + 1)] = report
            result["curve"].append(mem.record(step + 1, report))
            print("Checkpoint", result["curve"][-1], flush=True)
            torch.cuda.empty_cache()
    if multi:
        result["status"] = "integration_completed" if args.integration else "epochs_completed"
        result["stage"] = "finished"
        result["reason"] = "patience" if result.get("selection", {}).get("stop") else "limit"
        (root / "progress.json").write_text(json.dumps(result, indent=2, allow_nan=False))
        return
    if args.memorize:
        opt.zero_grad(set_to_none=True)
        del opt
        torch.cuda.empty_cache()
        result["stage"] = "training_sample"
        result["after"] = pilot.evaluate(model, tok, spec, sample, dtype)
        if args.curve:
            result["curve"].append(mem.record(points[-1], result["after"]))
        result["outcomes"] = {k: mem.outcomes(result[k]) for k in ("before", "after")}
        print("After", result["after"]["scores"], flush=True)
        result["status"] = "memorization_diagnostic_completed"
    elif args.pilot:
        opt.zero_grad(set_to_none=True)
        del opt
        result["stage"] = "save"
        adapter = args.out.with_suffix(".adapter")
        adapter.mkdir(exist_ok=False)
        model.save_pretrained(str(adapter), safe_serialization=True, save_embedding_layers=False)
        if not (adapter / "adapter_model.safetensors").stat().st_size:
            raise RuntimeError("Empty adapter")
        result["adapter"] = str(adapter)
        result["stage"] = "validation"
        torch.cuda.empty_cache()
        result["after"] = pilot.evaluate(model, tok, spec, evaluation_rows, dtype)
        print("After", result["after"]["scores"], flush=True)
        if log:
            result["pilot_metrics"] = plan_live.measure(
                log, len(result["updates"]), result["after"], model, tok, spec, groups, dtype)
        result["status"] = "pilot_completed"
    else:
        result["status"] = "smoke_passed"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("dataset", type=Path)
    cli.add_argument("format_report", type=Path)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--integration", action="store_true", help="Two small updates, no model selection")
    mode.add_argument("--epochs", type=int, choices=range(1, 6), help="Maximum full training epochs")
    cli.add_argument("--patience", type=int, default=2)
    mode.add_argument("--curve", action="store_true", help="Repeat the same batch and score at 10, 20 and 30 updates")
    mode.add_argument("--memorize", action="store_true", help="Repeat eight training cases without saving weights")
    mode.add_argument("--pilot", action="store_true", help="Train one epoch and save an adapter")
    mode.add_argument("--smoke", action="store_true", help="Load weights and run two temporary updates")
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--mlflow-port", type=int, help="Enable matched losses and local tracking for pilot or epoch runs")
    cli.add_argument("--v2", action="store_true", help="Use the pinned V2 training and validation splits")
    args = cli.parse_args()
    if args.v2 and (args.pilot or args.integration or args.memorize or args.curve):
        cli.error("V2 supports preflight, smoke or --epochs")
    digest = fmt.V2 if args.v2 else fmt.MANIFEST
    ntrain, nval = fmt.SIZES[digest]
    multi = args.integration or args.epochs is not None
    if multi and (args.out.suffix != ".json" or args.out.with_suffix(".epochs").exists()):
        cli.error("Use a fresh .json output with no matching .epochs directory")
    if args.patience < 1:
        cli.error("Patience must be positive")
    if args.mlflow_port is not None and (not (args.pilot or multi) or not 1 <= args.mlflow_port <= 65535):
        cli.error("Use --mlflow-port 1..65535 with --pilot, --integration or --epochs")
    if args.curve:
        args.memorize = True
    if args.pilot and (args.out.suffix != ".json" or args.out.with_suffix(".adapter").exists()):
        cli.error("Use a fresh .json path with no matching .adapter directory")
    args.out.parent.mkdir(exist_ok=True, parents=True)
    result = dict(status="failed", model=fmt.MODEL, revision=REV, limit=LIMIT,
                  pilot=args.pilot, memorize=args.memorize, smoke=args.smoke, accumulation=ACCUM, manifest=digest)
    with args.out.open("x", encoding="utf-8") as file:
        try:
            if args.mlflow_port is None:
                run(args, result)
            else:
                from evaluation.plan_live import session
                params = {k: result[k] for k in ("model", "revision", "manifest", "limit", "accumulation")}
                params.update(learning_rate=5e-5, rank=8, seed=17, epochs=1, training_examples=ntrain)
                name = "pilot-live"
                if multi:
                    name = "integration-only" if args.integration else "epochs-live"
                    params.update(epochs=args.epochs or 2, training_examples=8 if args.integration else ntrain,
                                  validation_examples=5 if args.integration else nval,
                                  patience="off" if args.integration else args.patience)
                with session(args.mlflow_port, name, params, result) as log:
                    run(args, result, log)
        except Exception as exc:
            result.update(status="failed", error=type(exc).__name__, detail=str(exc)[:1000])
            raise
        finally:
            import sys
            torch = sys.modules.get("torch")
            if torch and torch.cuda.is_initialized():
                result.update(peak_allocated_mib=torch.cuda.max_memory_allocated(0)//2**20,
                              peak_reserved_mib=torch.cuda.max_memory_reserved(0)//2**20)
            json.dump(result, file, indent=2)
            print(json.dumps({k: v for k, v in result.items()
                              if k not in ("before", "after", "order", "lengths", "updates", "intermediate", "epoch_orders", "history")}
                             if args.pilot or args.memorize or multi else result, indent=2))


if __name__ == "__main__":
    main()
