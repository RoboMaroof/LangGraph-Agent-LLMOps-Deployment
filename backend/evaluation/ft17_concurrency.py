"""Closed-loop FT17 benchmark for one local Uvicorn process."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import random
from time import perf_counter

import httpx

from evaluation.ft17_benchmark import CASES, sample, summarize


def schedule(rounds):
    names = list(CASES)
    rng = random.Random(17)
    for _ in range(rounds):
        rng.shuffle(names)
        yield from names


def measure(client, workers, rounds, send=sample):
    names = list(schedule(rounds))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        def call(name):
            return send(client, name)
        warm = list(pool.map(call, CASES))
        start = perf_counter()
        rows = list(pool.map(call, names))
        seconds = perf_counter() - start
    seen = set()
    for row in warm + rows:
        if row.get("trace"):
            if row["trace"] in seen:
                row["failures"].append("duplicate_trace")
            seen.add(row["trace"])
    stats = summarize(rows)
    return dict(workers=workers, seconds=seconds, warmup=summarize(warm),
                passed_per_second=round(stats["passed"]/seconds, 2), overall=stats,
                groups={k: summarize([r for r in rows if r["expected"] == k])
                        for k in sorted({r["expected"] for r in rows})},
                warmup_samples=warm, samples=rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rounds", type=int, default=50)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    if args.rounds < 1 or args.out.exists():
        p.error("Use positive rounds and a fresh output path")
    args.out.parent.mkdir(exist_ok=True, parents=True)
    runs = []
    with httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False, timeout=10) as client:
        try:
            client.get("/health").raise_for_status()
        except httpx.HTTPError:
            p.error("Start engineering.api:app on 127.0.0.1:8000")
        for workers in (1, 2, 4):
            result = measure(client, workers, args.rounds)
            runs.append(result)
            s = result["overall"]
            print("Clients", workers, "passed", s["passed"], "/", s["attempts"],
                  "passed/s", result["passed_per_second"], "client ms", s["client_ms"])
            for name in ("lock", "graph", "embed"):
                print(name, s["nodes_and_graph_ms"].get(name))
            if s["failures"] or result["warmup"]["failures"]:
                print("Stopping after failed checks", s["failures"], result["warmup"]["failures"])
                break
    with args.out.open("x", encoding="utf8") as f:
        json.dump(dict(rounds=args.rounds, seed=17, runs=runs,
                       finished_utc=datetime.now(timezone.utc).isoformat()), f, indent=2)
    print("Report", args.out)
    if any(r[k]["failures"] for r in runs for k in ("warmup", "overall")):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
