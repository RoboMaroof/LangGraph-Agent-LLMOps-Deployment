"""One-epoch helpers for the fixed pilot. Generated functions are never executed."""
import json
import random
import re

TOOLS = ("ask", "review", "compare")
STOPS = ("clarify", "unsupported")


def order(n, accumulation):
    if n != 80 or n % accumulation:
        raise ValueError("Expected complete batches of 80 training examples")
    indices = list(range(n))
    random.Random(17).shuffle(indices)
    return indices


def distinct(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Repeated key")
    return dict(pairs)


def parse(text):
    match = re.fullmatch(r"\s*<tool_call>\s*(.*?)\s*</tool_call>\s*", text, re.S)
    if not match:
        return None
    try:
        fn = json.loads(match[1], object_pairs_hook=distinct)
    except ValueError:
        return None
    if not isinstance(fn, dict) or set(fn) != {"name", "arguments"}:
        return None
    name, args = fn["name"], fn["arguments"]
    if name not in TOOLS + STOPS or not isinstance(args, dict):
        return None
    if name != "compare":
        return fn if not args else None
    if (set(args) == {"product", "variant", "before", "after"}
            and args["product"] in ("RX42", "PX21") and args["variant"] in ("base", "sport")
            and args["before"] in ("A", "B", "C") and args["after"] in ("A", "B", "C")
            and args["before"] != args["after"]):
        return fn
    return None


def summary(rows):
    return dict(n=len(rows), valid=sum(r["prediction"] is not None for r in rows),
                exact=sum(r["exact"] for r in rows),
                route_correct=sum((r["prediction"] or {}).get("name") == r["gold"]["name"] for r in rows),
                exact_by_action={a: sum(r["exact"] for r in rows if r["gold"]["name"] == a)
                                 for a in TOOLS + STOPS},
                unnecessary=sum((r["prediction"] or {}).get("name") in TOOLS
                                for r in rows if r["gold"]["name"] in STOPS),
                invalid_on_stop=sum(r["prediction"] is None for r in rows if r["gold"]["name"] in STOPS))


def prompt(tok, spec, question):
    messages = [dict(role="system", content=spec["system"]), dict(role="user", content=question)]
    return tok.apply_chat_template(messages, tools=spec["tools"], tokenize=True, add_generation_prompt=True)


def evaluate(model, tok, spec, validation, dtype):
    import torch
    from transformers import GenerationConfig
    config = GenerationConfig(do_sample=False, num_beams=1, max_new_tokens=96, use_cache=True,
                              eos_token_id=tok.eos_token_id, pad_token_id=tok.eos_token_id)
    model.eval()
    rows = []
    with torch.inference_mode(), torch.autocast("cuda", dtype=dtype):
        for i, row in enumerate(validation, 1):
            prefix = prompt(tok, spec, row["question"])
            ids = torch.tensor([prefix], device="cuda:0")
            output = model.generate(input_ids=ids, attention_mask=torch.ones_like(ids),
                                    generation_config=config)
            new = output[0, len(prefix):].tolist()
            ended = bool(new and new[-1] == tok.eos_token_id)
            raw = tok.decode(new[:-1] if ended else new, skip_special_tokens=False)
            pred = parse(raw) if ended else None
            rows.append(dict(id=i, question=row["question"], gold=row["target"], prediction=pred,
                             raw=raw, ended=ended, exact=pred == row["target"]))
    return dict(scores=summary(rows), rows=rows)
