"""Repeat the four-client FT17 workload in A/B/B/A order on local Uvicorn."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
import time

import httpx

from evaluation.ft17_benchmark import stats
from evaluation.ft17_concurrency import measure

URL = "http://127.0.0.1:8017"


def check_mode(client, bypass):
    for q, expected in [("Current gap?", bypass), ("Current base gap?", False)]:
        response = client.post("/ask", json={"question": q})
        response.raise_for_status()
        if response.json().get("lock_bypassed") is not expected:
            raise RuntimeError("Unexpected server mode. Check the bypass patch.")


@contextmanager
def server(bypass):
    app = "engineering.bypass_api:app" if bypass else "engineering.api:app"
    cmd = [sys.executable, "-m", "uvicorn", app, "--host", "127.0.0.1",
           "--port", "8017", "--log-level", "warning", "--no-access-log"]
    with httpx.Client(base_url=URL, timeout=10, trust_env=False) as client:
        try:
            client.get("/health", timeout=1)
        except httpx.ConnectError:
            pass
        else:
            raise RuntimeError("Port 8017 already in use")
        process = subprocess.Popen(cmd)
        try:
            deadline = time.monotonic() + 120
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError("Startup failed. Check index access and port 8017.")
                try:
                    client.get("/health").raise_for_status()
                    break
                except httpx.ConnectError:
                    time.sleep(0.25)
            else:
                raise TimeoutError("Server did not become ready")
            check_mode(client, bypass)
            yield client
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=20)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def summary(run):
    rows = run["samples"]
    if any(r["failures"] for r in rows + run["warmup_samples"]):
        raise ValueError("Regression failure. Inspect saved run.")
    def p95(search):
        return stats(r["client_ms"] for r in rows if ("embed" in r["ms"]) == search)["p95"]
    return dict(passed=run["overall"]["passed"], passed_s=run["passed_per_second"],
                no_search_p95=p95(False), search_p95=p95(True),
                overall_p95=run["overall"]["client_ms"]["p95"],
                above_100ms=sum(r["client_ms"] > 100 for r in rows))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--rounds", type=int, default=50)
    args = p.parse_args()
    if args.rounds < 1 or args.out.exists():
        p.error("Choose positive rounds and a new directory")
    args.out.mkdir(parents=True)
    results = {}
    for label in ("A1", "B1", "B2", "A2"):
        print("Starting", label, flush=True)
        with server(label.startswith("B")) as client:
            run = measure(client, 4, args.rounds)
        (args.out / (label + ".json")).write_text(json.dumps(run, indent=2), encoding="utf8")
        results[label] = summary(run)
        print(label, results[label], flush=True)
    (args.out / "summary.json").write_text(json.dumps(results, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
