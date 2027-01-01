"""CPU-only Qwen chat-template audit. Reads train and validation only."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median

MODEL = "Qwen/Qwen2.5-3B-Instruct"
MANIFEST = "66cedc85450651fb851ac659eeaf55f41c6463d03f103855355f06574afa8e20"


V2 = "4e9a670d8eea39e2008a716ace851912560d5aa4f74e6ced6f499b9d92f5daf7"
SIZES = {MANIFEST: (80, 20), V2: (480, 120)}


def load_data(folder, digest=MANIFEST):
    raw = (folder / "manifest.json").read_bytes()
    if digest not in SIZES or sha256(raw).hexdigest() != digest:
        raise ValueError("Expected the selected unchanged pilot manifest")
    spec = json.loads(raw)
    groups = {}
    for name in ("train", "validation"):
        data = (folder / (name + ".jsonl")).read_bytes()
        if sha256(data).hexdigest() != spec["sha256"][name]:
            raise ValueError(f"{name} digest mismatch")
        groups[name] = [json.loads(s) for s in data.splitlines()]
        if len(groups[name]) != spec["counts"][name]:
            raise ValueError(f"{name} count mismatch")
    return spec, groups


def encode(tok, spec, row):
    messages = [dict(role="system", content=spec["system"]),
                dict(role="user", content=row["question"])]
    reply = dict(role="assistant", content="", tool_calls=[
        dict(type="function", function=row["target"])])
    prefix = tok.apply_chat_template(messages, tools=spec["tools"],
                                     tokenize=True, add_generation_prompt=True)
    ids = tok.apply_chat_template(messages + [reply], tools=spec["tools"],
                                  tokenize=True, add_generation_prompt=False)
    if not prefix or ids[:len(prefix)] != prefix:
        raise ValueError("Training and generation token prefixes differ")
    answer = ids[len(prefix):]
    if answer.count(tok.eos_token_id) != 1:
        raise ValueError("Expected one assistant end token")
    end = answer.index(tok.eos_token_id)
    if tok.decode(answer[end+1:]).strip():
        raise ValueError("Unexpected tokens after assistant message")
    text = tok.decode(answer[:end], skip_special_tokens=False)
    match = re.fullmatch(r"\s*<tool_call>\s*(.*?)\s*</tool_call>\s*", text, re.S)
    if not match or json.loads(match[1]) != row["target"]:
        raise ValueError("Rendered tool call differs from target")
    # Only the assistant call and its terminating token contribute to loss.
    active = answer[:end+1]
    return prefix + active, [-100] * len(prefix) + active


def describe(values):
    return dict(min=min(values), median=median(values), max=max(values))


def audit(tok, spec, rows):
    total, active, actions = [], [], Counter()
    for row in rows:
        ids, labels = encode(tok, spec, row)
        total.append(len(ids))
        active.append(sum(t != -100 for t in labels))
        actions[row["target"]["name"]] += 1
    return dict(n=len(rows), tokens=describe(total), supervised=describe(active),
                over_limit={str(n): sum(v > n for v in total) for n in (512, 768, 1024, 1536)},
                actions=dict(actions))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--revision", default="main", help="HF revision or saved commit")
    parser.add_argument("--v2", action="store_true")
    args = parser.parse_args()
    digest = V2 if args.v2 else MANIFEST
    if args.out.exists():
        parser.error("Use a new output file")
    spec, groups = load_data(args.dataset, digest)
    import transformers
    from huggingface_hub import hf_hub_download
    config = Path(hf_hub_download(MODEL, "tokenizer_config.json", revision=args.revision))
    revision = config.parent.name
    if not re.fullmatch("[0-9a-f]{40}", revision):
        parser.error("Could not resolve the tokenizer commit")
    vocab = Path(hf_hub_download(MODEL, "tokenizer.json", revision=revision))
    tok = transformers.Qwen2TokenizerFast.from_pretrained(str(config.parent), local_files_only=True)
    result = dict(model=MODEL, revision=revision, transformers=transformers.__version__,
                  manifest_sha256=digest, tokenizer_files={
                      f.name: sha256(f.read_bytes()).hexdigest() for f in (config, vocab)})
    print("Tokenizer", MODEL, revision)
    for name, rows in groups.items():
        result[name] = audit(tok, spec, rows)
        print(name, result[name])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print(f"PASS: verified {sum(map(len, groups.values()))} targets, generation prefixes and loss masks")


if __name__ == "__main__":
    main()
