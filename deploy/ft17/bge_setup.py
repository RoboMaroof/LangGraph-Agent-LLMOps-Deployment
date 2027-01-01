"""Prepare and verify the FT17 embedding snapshot with the Python standard library."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile
from urllib.request import urlopen

MODEL = "BAAI/bge-small-en-v1.5"
REV = "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a"
KEY = "models--" + MODEL.replace("/", "--")
LOCK = Path(__file__).with_name("bge-lock.json")
FILES = ("modules.json", "config.json", "model.safetensors", "tokenizer_config.json",
         "vocab.txt", "tokenizer.json", "special_tokens_map.json", "1_Pooling/config.json",
         "config_sentence_transformers.json", "sentence_bert_config.json")


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def validate(data):
    hashes = data["sha256"]
    if data["model"] != MODEL or data["revision"] != REV or set(hashes) != set(FILES):
        raise ValueError("Unexpected BGE model, revision or file inventory")
    if not all(re.fullmatch("[a-f0-9]{64}", value) for value in hashes.values()):
        raise ValueError("Invalid digest")
    return hashes


def verify(root, hashes):
    if (root / "refs/main").read_text().strip() != REV:
        raise ValueError(f"Expected BGE revision {REV}. See deploy/ft17/BGE.md")
    for name in FILES:
        source = root / "snapshots" / REV / name
        if root.resolve() not in source.resolve(strict=True).parents or digest(source) != hashes[name]:
            raise ValueError(f"Invalid BGE file: {name}")


def locked():
    return validate(json.loads(LOCK.read_text()))


def import_report(folder):
    """One-time maintainer migration from the verified clean42 experiment."""
    meta = json.loads((folder / "report.json").read_text())
    rows = json.loads((folder / "hashes.json").read_text())
    if (meta["revision"] != REV or meta["pinned_check"] != "passed"
            or meta["files"] != len(FILES) or rows["image"] != rows["download"]):
        raise ValueError("Expected matching image and download from a successful clean42 report")
    data = dict(model=MODEL, revision=REV, sha256=rows["image"])
    verify(folder / "hf/hub" / KEY, validate(data))
    text = json.dumps(data, indent=2, sort_keys=True) + "\n"
    if LOCK.exists() and LOCK.read_text() == text:
        return
    with LOCK.open("x") as f:
        f.write(text)


def prepare(hub, download=False):
    hashes = locked()
    target = hub / KEY
    if target.exists() or not download:
        verify(target, hashes)
        return
    hub.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=hub) as tmp:
        root = Path(tmp) / KEY
        for name in FILES:
            dest = root / "snapshots" / REV / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            print("Fetching", name, flush=True)
            with urlopen(f"https://huggingface.co/{MODEL}/resolve/{REV}/{name}", timeout=90) as r:
                with dest.open("xb") as f:
                    shutil.copyfileobj(r, f, 1024 * 1024)
            if digest(dest) != hashes[name]:
                raise ValueError(f"Download mismatch: {name}")
        (root / "refs").mkdir()
        (root / "refs/main").write_text(REV + "\n")
        verify(root, hashes)
        root.rename(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--import-report", type=Path)
    group.add_argument("--fetch", type=Path, help="Dedicated hub directory")
    group.add_argument("--verify", type=Path, help="Offline check of a hub directory")
    args = parser.parse_args()
    if args.import_report:
        import_report(args.import_report)
    else:
        prepare(args.fetch or args.verify, args.fetch is not None)
    print("PASS", MODEL, REV, len(FILES), "verified files")
