"""Test the local FT17 API image in isolation. Run from a trusted checkout."""
import argparse
import json
from pathlib import Path
import subprocess
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
INDEX = "/home/ft17/.local/share/ft17-pilot"
READY = "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health',timeout=2).close()"
# Use the image's httpx and ingestion modules. Copy only the two evaluation
# modules via stdin. No checkout, host cache or Docker socket is mounted.
RUN = """
import json, sys, tempfile
from pathlib import Path
import httpx
with tempfile.TemporaryDirectory() as d:
    pkg = Path(d) / 'evaluation'
    pkg.mkdir()
    (pkg / '__init__.py').touch()
    data = json.load(sys.stdin)
    for name in ('ft17_benchmark.py', 'ft17_quality.py'):
        (pkg / name).write_text(data[name], encoding='utf8')
    from ingestion.local_specs import DEFAULT_DOCS
    if {p.name: p.read_text() for p in DEFAULT_DOCS.glob("FT17-*.txt")} != data["docs"]:
        raise RuntimeError("FT17 fixtures differ between image and checkout")
    sys.path.insert(0,d)
    from evaluation.ft17_quality import run
    with httpx.Client(base_url='http://127.0.0.1:8000',trust_env=False,timeout=30) as client:
        print(json.dumps(run(client)))
"""


def docker(*args, payload=None, timeout=60):
    return subprocess.check_output(["docker", *args], input=payload, text=True,
                                   timeout=timeout).strip()


def run_once(image, volume, number, modules):
    cid = docker("create", "--network", "none", "--mount",
                 f"type=volume,src={volume},dst={INDEX}", image)
    try:
        docker("start", cid)
        for _ in range(90):
            probe = subprocess.run(["docker", "exec", cid, "python", "-c", READY],
                                   capture_output=True, timeout=10)
            if probe.returncode == 0:
                break
            if docker("inspect", "-f", "{{.State.Running}}", cid) != "true":
                raise RuntimeError("API exited during startup")
            time.sleep(1)
        else:
            raise RuntimeError("API startup timed out")
        logs = subprocess.check_output(["docker", "logs", cid], text=True,
                                       stderr=subprocess.STDOUT, timeout=20)
        prefix = "Indexed " if number == 1 else "Reusing "
        names = [line.split()[1] for line in logs.splitlines()
                 if line.startswith(prefix + "ft17_")]
        if len(names) != 1:
            raise RuntimeError("Expected one startup marker: " + prefix)
        result = json.loads(docker("exec", "-i", cid, "python", "-c", RUN,
                                   payload=modules, timeout=480))
        print(number, cid[:12], prefix + names[0], result["passed"], "/", result["total"],
              flush=True)
        return dict(container=cid, collection=names[0], quality=result)
    finally:
        try:
            docker("stop", "-t", "30", cid, timeout=45)
        finally:
            docker("rm", "-f", cid)


def validate(rounds):
    first, second = rounds
    if first["container"] == second["container"] or first["collection"] != second["collection"]:
        raise RuntimeError("Expected a new container and the same index")
    names = [{case["case"] for case in row["quality"]["cases"]} for row in rounds]
    if len(names[0]) != 14 or names[0] != names[1]:
        raise RuntimeError("Expected the same 14 distinct cases")
    for row in rounds:
        q = row["quality"]
        if q["passed"] != 14 or q["total"] != 14 or len(q["cases"]) != 14 or not all(
                case["passed"] is True for case in q["cases"]):
            raise RuntimeError("FT17 quality regression. Inspect the report.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", default="ft17-local-api:v1")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("Use a new report filename")
    image = docker("image", "inspect", "-f", "{{.Id}}", args.image)
    modules = {name: (ROOT / "backend/evaluation" / name).read_text(encoding="utf8")
                          for name in ("ft17_benchmark.py", "ft17_quality.py")}
    modules["docs"] = {p.name: p.read_text() for p in
                       (ROOT / "examples/engineering/docs").glob("FT17-*.txt")}
    modules = json.dumps(modules)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    volume = docker("volume", "create", "--label", "ft17.check=" + uuid.uuid4().hex)
    if not volume or volume == "ft17local_index":
        raise RuntimeError("Expected a disposable volume")
    print("Image", image, "Temporary volume", volume, flush=True)
    try:
        rounds = [run_once(image, volume, i, modules) for i in (1, 2)]
        with args.out.open("x") as f:
            json.dump(dict(image=image, rounds=rounds), f, indent=2)
        validate(rounds)
    finally:
        docker("volume", "rm", volume)
    print("PASS 14/14 twice, index reused, temporary volume removed", args.out)


if __name__ == "__main__":
    main()
