"""Audit a pilot and optionally replay the saved adapter. No tool execution."""
import argparse
from collections import Counter
import json
from pathlib import Path

from evaluation import plan_format as fmt, plan_pilot as pilot, plan_probe as probe


def subset(train):
    picks = {}
    for row in train:
        picks.setdefault((row["target"]["name"], row["family"]), row)
    expected = {(a, f"pattern-{i}") for a in pilot.TOOLS + pilot.STOPS for i in range(4)}
    if set(picks) != expected:
        raise ValueError("Unexpected training families")
    return list(picks.values())


def audit(data, validation):
    if (data["status"], data["model"], data["revision"], data["manifest"]) != (
            "pilot_completed", fmt.MODEL, probe.REV, fmt.MANIFEST):
        raise ValueError("Expected the original completed pilot")
    result = {}
    for phase in ("before", "after"):
        rows = data[phase]["rows"]
        counts = Counter()
        for i, (row, item) in enumerate(zip(rows, validation, strict=True), 1):
            if (row["id"], row["question"], row["gold"]) != (i, item["question"], item["target"]):
                raise ValueError("Validation mismatch")
            pred = pilot.parse(row["raw"]) if row["ended"] else None
            if pred != row["prediction"] or row["exact"] != (pred == item["target"]):
                raise ValueError("Stale prediction or score")
            if not row["ended"]:
                counts["unfinished"] += 1
                continue
            try:
                raw = row["raw"].strip()
                if not (raw.startswith("<tool_call>") and raw.endswith("</tool_call>")):
                    raise ValueError
                fn = json.loads(raw[11:-12], object_pairs_hook=pilot.distinct)
                if not isinstance(fn, dict) or not isinstance(fn.get("arguments"), dict):
                    raise ValueError
            except ValueError:
                counts["bad_structure"] += 1
                continue
            counts["raw_name_correct"] += int(fn.get("name") == row["gold"]["name"])
            if not pred and "properties" in fn["arguments"] and "required" in fn["arguments"]:
                counts["schema_in_arguments"] += 1
        if pilot.summary(rows) != data[phase]["scores"]:
            raise ValueError("Inconsistent totals")
        result[phase] = dict(data[phase]["scores"], **counts)
    pairs = list(zip(data["before"]["rows"], data["after"]["rows"], strict=True))
    result["lost"] = [a["id"] for a, b in pairs if a["exact"] and not b["exact"]]
    result["gained"] = [a["id"] for a, b in pairs if b["exact"] and not a["exact"]]
    return result


def differences(original, replay):
    return {field: [a["id"] for a, b in zip(original, replay, strict=True)
                    if a[field] != b[field]] for field in ("raw", "ended", "prediction")}


def load_adapter(args, data):
    from importlib.metadata import version
    import torch
    from huggingface_hub import hf_hub_download
    from transformers import AutoModelForCausalLM, BitsAndBytesConfig, Qwen2TokenizerFast
    from peft import PeftModel, prepare_model_for_kbit_training

    report = json.loads(args.format_report.read_text())
    probe.verify(report)
    if any(version(k) != v for k, v in data["versions"].items()):
        raise ValueError("Pilot package versions differ")
    if not torch.cuda.is_available() or data["dtype"] != "torch.bfloat16" or not torch.cuda.is_bf16_supported():
        raise RuntimeError("Expected pilot BF16 CUDA environment")
    adapter = args.report.with_suffix(".adapter")
    weights = adapter / "adapter_model.safetensors"
    config = json.loads((adapter / "adapter_config.json").read_text())
    if (config["base_model_name_or_path"] != fmt.MODEL or config["r"] != 8
            or config["lora_alpha"] != 16 or set(config["target_modules"]) != {"q_proj", "v_proj"}):
        raise ValueError("Adapter configuration mismatch")
    result = dict(adapter_sha256=fmt.sha256(weights.read_bytes()).hexdigest(),
                  gpu=torch.cuda.get_device_name(0))
    for name in ("tokenizer_config.json", "tokenizer.json"):
        path = Path(hf_hub_download(fmt.MODEL, name, revision=probe.REV, local_files_only=True))
        if fmt.sha256(path.read_bytes()).hexdigest() != report["tokenizer_files"][name]:
            raise ValueError("Tokenizer changed")
    tok = Qwen2TokenizerFast.from_pretrained(str(path.parent), local_files_only=True)
    dtype = torch.bfloat16
    quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                               bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=dtype)
    base = AutoModelForCausalLM.from_pretrained(
        fmt.MODEL, revision=probe.REV, device_map={"": 0}, torch_dtype=dtype, local_files_only=True,
        use_safetensors=True, quantization_config=quant, attn_implementation="sdpa")
    base.config.use_cache = False
    base = prepare_model_for_kbit_training(base, use_gradient_checkpointing=False)
    model = PeftModel.from_pretrained(base, str(adapter), is_trainable=False, local_files_only=True)
    model.eval()
    return model, tok, dtype, result


def replay(args, data, spec, groups):
    model, tok, dtype, result = load_adapter(args, data)
    sample = subset(groups["train"])

    def measure(phase):
        val = pilot.evaluate(model, tok, spec, groups["validation"], dtype)
        changes = differences(data[phase]["rows"], val["rows"])
        print(phase, "validation differences", changes, flush=True)
        seen = pilot.evaluate(model, tok, spec, sample, dtype)
        print(phase, "training sample", seen["scores"], flush=True)
        result[phase] = dict(validation=val, differences=changes, training_sample=seen)

    with model.disable_adapter():
        measure("before")
    measure("after")
    result["reproduced"] = not any(ids for phase in ("before", "after")
                                   for ids in result[phase]["differences"].values())
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("dataset", type=Path)
    p.add_argument("report", type=Path)
    p.add_argument("--format-report", type=Path, help="Enable local GPU replay")
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    if bool(args.format_report) != bool(args.out):
        p.error("Supply both --format-report and --out for replay")
    spec, groups = fmt.load_data(args.dataset)
    data = json.loads(args.report.read_text())
    scores = audit(data, groups["validation"])
    print(json.dumps(scores, indent=2), flush=True)
    if args.out:
        if args.out.exists():
            raise FileExistsError(args.out)
        result = replay(args, data, spec, groups)
        with args.out.open("x") as f:
            json.dump(dict(audit=scores, **result), f, indent=2)
        print("Reproduced:", result["reproduced"])
        if not result["reproduced"]:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
