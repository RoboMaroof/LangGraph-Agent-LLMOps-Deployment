"""Check integration outputs locally and package an explicit list of cloud inputs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from evaluation import plan_format, plan_probe, plan_memorize, plan_pilot

MODULES = "format probe epochs live loss memorize pairs pilot replay tracking".split()


def read(path):
    return json.loads(path.read_text())


def verify(report, groups):
    data = read(report)
    if (data["status"], data["mode"], data["model"], data["revision"], data["manifest"]) != (
            "integration_completed", "integration", plan_format.MODEL, plan_probe.REV, plan_format.MANIFEST):
        raise ValueError("Expected the completed integration run")
    root = report.with_suffix(".epochs")
    if len(data["history"]) != 3 or len(data["updates"]) != 2:
        raise ValueError("Incomplete integration")
    expected = dict(train=plan_memorize.select(groups["train"]), validation=[
        next(r for r in groups["validation"] if r["target"]["name"] == a)
        for a in plan_pilot.TOOLS + plan_pilot.STOPS])
    digests = []
    for i, history in enumerate(data["history"]):
        folder = root / f"epoch-{i:02d}"
        scores = read(folder / "scores.json")
        if scores["step"] != i or history != dict(scores["metrics"], step=i):
            raise ValueError("Score history mismatch")
        for name, cases in expected.items():
            rows = scores["splits"][name]["generated"]["rows"]
            for row, src in zip(rows, cases, strict=True):
                pred = plan_pilot.parse(row["raw"]) if row["ended"] else None
                if (row["question"] != src["question"] or row["gold"] != src["target"]
                        or pred != row["prediction"] or (pred == row["gold"]) != row["exact"]):
                    raise ValueError("Saved prediction mismatch")
            if sum(r["exact"] for r in rows) / len(cases) != history[name + "_exact"]:
                raise ValueError("Exact metric mismatch")
        if i:
            config = read(folder / "adapter_config.json")
            weights = (folder / "adapter_model.safetensors").read_bytes()
            if (config["base_model_name_or_path"] != data["model"] or config["r"] != 8
                    or set(config["target_modules"]) != {"q_proj", "v_proj"} or not weights):
                raise ValueError("Unexpected adapter")
            digests.append(sha256(weights).hexdigest())
    if digests[0] == digests[1]:
        raise ValueError("Identical adapter files")
    return digests


def package(dataset, out, *, v2=False):
    digest = plan_format.V2 if v2 else plan_format.MANIFEST
    plan_format.load_data(dataset, digest)
    code = Path(__file__).resolve().parent
    training = code.parents[1] / "training" / "pilot"
    files = {"evaluation/__init__.py": b""}
    for module in MODULES:
        path = code / f"plan_{module}.py"
        files["evaluation/" + path.name] = path.read_bytes()
    for name in ("manifest.json", "train.jsonl", "validation.jsonl"):
        files[("dataset-v2/" if v2 else "dataset-v1/") + name] = (dataset / name).read_bytes()
    for name in ("requirements-format.txt", "requirements-probe.txt", "DATASET-V2.md" if v2 else "PORTABLE.md"):
        files[name] = (training / name).read_bytes()
    checks = "".join(f"{sha256(content).hexdigest()}  {name}\n" for name, content in files.items())
    with ZipFile(out, "x", compression=ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
        archive.writestr("SHA256SUMS", checks)
    with ZipFile(out) as archive:
        if archive.testzip() or any(archive.read(k) != v for k, v in files.items()):
            raise ValueError("Archive verification failed")
    return sha256(out.read_bytes()).hexdigest()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--v2", action="store_true", help="Package an audited V2 directory directly")
    args = cli.parse_args()
    if args.v2:
        if not args.out:
            cli.error("V2 requires --out")
        print("Bundle SHA256", package(args.folder, args.out, v2=True))
        raise SystemExit(0)
    dataset = args.folder / "dataset-v1"
    _, groups = plan_format.load_data(dataset)
    print("Verified scores and distinct adapter files", verify(args.folder / "integration-v1.json", groups))
    if args.out:
        print("Bundle", args.out, "SHA256", package(dataset, args.out))
