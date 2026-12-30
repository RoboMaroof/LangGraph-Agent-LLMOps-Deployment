"""Copy only the cached public BGE snapshot and its revision pointer."""
import os
from pathlib import Path
import re
import shutil
import sys


def stage(hub, dest):
    model = "models--BAAI--bge-small-en-v1.5"
    src = hub / model
    ref = src / "refs/main"
    if not ref.is_file():
        raise SystemExit(f"Missing cached BGE revision at {ref}. See deploy/ft17/BGE.md for setup.")
    revision = ref.read_text().strip()
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise SystemExit("Unexpected BGE revision.")
    out = dest / model
    (out / "refs").mkdir(parents=True)
    (out / "refs/main").write_text(revision)
    paths = ["modules.json", "config.json", "model.safetensors", "tokenizer_config.json",
             "vocab.txt", "tokenizer.json", "special_tokens_map.json", "1_Pooling/config.json",
             "config_sentence_transformers.json", "sentence_bert_config.json"]
    for filename in paths:
        part = Path("snapshots") / revision / filename
        if filename in ("config_sentence_transformers.json", "sentence_bert_config.json") and not (src / part).is_file():
            continue
        source = (src / part).resolve(strict=True)
        if src.resolve() not in source.parents:
            raise ValueError(f"Unexpected cache link for {filename}")
        (out / part).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, out / part)
    if __package__:
        from .bge_setup import locked, verify
    else:
        from bge_setup import locked, verify
    verify(out, locked())
    print("Staged BGE revision", revision)


if __name__ == "__main__":
    home = Path(os.getenv("HF_HOME", Path.home() / ".cache/huggingface"))
    stage(Path(os.getenv("HF_HUB_CACHE", home / "hub")), Path(sys.argv[1]))
