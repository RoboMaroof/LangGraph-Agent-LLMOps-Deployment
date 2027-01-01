"""Linux FT17 /ask comparison. Keep the healthy ft17local Compose pilot running."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from importlib.metadata import version
import json
from pathlib import Path
from statistics import mean
import subprocess
import sys
import time

import httpx

from evaluation.ft17_concurrency import measure

ROOT = Path(__file__).resolve().parents[2]
PORT = 8017
ORDER = ("native", "docker", "docker", "native")


def docker_api():
    cid = subprocess.check_output([
        "docker", "compose", "-p", "ft17local", "-f", str(ROOT / "deploy/ft17/compose.yaml"),
        "ps", "-q", "api"], text=True).strip()
    if len(cid.splitlines()) != 1:
        raise RuntimeError("Start the FT17 pilot and wait for one healthy API")
    meta = json.loads(subprocess.check_output(["docker", "inspect", cid]))[0]
    state = meta["State"]
    if state.get("Health", {}).get("Status") != "healthy" or not state["Running"]:
        raise RuntimeError("Docker API is not healthy")
    return dict(pid=state["Pid"], image=meta["Image"], container=meta["Id"])


def rss(pid):
    # Host PID in both cases. This is a point sample of resident memory.
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return round(int(line.split()[1]) / 1024, 2)
    except OSError:
        pass
    return None


@contextmanager
def native(client, log):
    try:
        client.get("/health", timeout=1)
    except httpx.ConnectError:
        pass
    else:
        raise RuntimeError(f"Port {PORT} is busy")
    cmd = [sys.executable, "-m", "uvicorn", "engineering.api:app", "--host", "127.0.0.1",
           "--port", str(PORT), "--workers", "1"]
    with log.open("x") as stream:
        proc = subprocess.Popen(cmd, cwd=ROOT / "backend", stdout=stream, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    raise RuntimeError(f"Native startup failed. Inspect {log}")
                try:
                    client.get("/health", timeout=2).raise_for_status()
                    break
                except httpx.ConnectError:
                    time.sleep(0.25)
            else:
                raise TimeoutError(f"Native startup timeout. Inspect {log}")
            yield proc
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def summarize_block(label, run, memory):
    for key in ("warmup", "overall"):
        s = run[key]
        if s["failures"] or s["passed"] != s["attempts"] or not s["passed"]:
            raise ValueError(f"{label} {key} failed. Inspect the raw block.")
    data = run["overall"]
    return dict(runtime=label, clients=run["workers"], passed=data["passed"],
                passed_s=run["passed_per_second"], p50_ms=data["client_ms"]["p50"],
                p95_ms=data["client_ms"]["p95"],
                embed_p95_ms=data["nodes_and_graph_ms"]["embed"]["p95"],
                rss_after_mib=memory)


def deltas(rows):
    if tuple(r["runtime"] for r in rows) != ORDER or len({r["clients"] for r in rows}) != 1:
        raise ValueError("Expected four matched ABBA blocks")
    result = {}
    for key in ("passed_s", "p50_ms", "p95_ms", "rss_after_mib"):
        if any(r[key] is None for r in rows):
            result[key] = None
            continue
        a, b = (mean(r[key] for r in rows if r["runtime"] == name) for name in ORDER[:2])
        result[key] = round(100 * (b/a - 1), 2) if a else None
    return result


def save(path, data):
    with path.open("x") as f:
        json.dump(data, f, indent=2, allow_nan=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=50)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.rounds < 1 or args.out.exists():
        parser.error("Choose positive rounds and a fresh output directory")
    target = docker_api()
    args.out.mkdir(parents=True)
    print("Reports:", args.out, flush=True)
    summary = dict(started=datetime.now(timezone.utc).isoformat(), docker=target,
                   rounds=args.rounds, seed=17, native_python=sys.version,
                   native_packages={k: version(k) for k in ("torch", "langgraph", "qdrant-client",
                                                           "sentence-transformers", "uvicorn")},
                   blocks=[], docker_relative_percent={})
    with httpx.Client(base_url=f"http://127.0.0.1:{PORT}", timeout=15, trust_env=False) as host, \
         httpx.Client(base_url="http://127.0.0.1:8000", timeout=15, trust_env=False) as container, \
         native(host, args.out / "native.log") as proc:
        clients = {"native": host, "docker": container}
        pids = {"native": proc.pid, "docker": target["pid"]}
        for workers in (1, 4):
            rows = []
            for i, label in enumerate(ORDER, 1):
                run = measure(clients[label], workers, args.rounds)
                memory = rss(pids[label])
                save(args.out / f"{workers}-{i}-{label}.json", run)
                if proc.poll() is not None or docker_api() != target:
                    raise RuntimeError("API process changed during the experiment")
                row = summarize_block(label, run, memory)
                rows.append(row)
                print(row, flush=True)
            summary["blocks"].extend(rows)
            summary["docker_relative_percent"][workers] = deltas(rows)
            print(workers, "clients, Docker vs native (%)", deltas(rows), flush=True)
    save(args.out / "summary.json", summary)


if __name__ == "__main__":
    main()
