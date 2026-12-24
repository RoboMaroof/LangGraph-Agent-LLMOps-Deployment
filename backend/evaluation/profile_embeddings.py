"""Linux CPU microbenchmark for the existing cached FT17 query encoder."""
import argparse
import json
import os
from pathlib import Path
import random
import resource
import subprocess
import sys
from time import perf_counter, process_time

import numpy as np

from evaluation.ft17_benchmark import CASES, stats
from providers.local_embeddings import LocalEmbeddings, MODEL


def schedule(rounds):
    names = [k for k, case in CASES.items() if case[2]]
    rng = random.Random(17)
    for _ in range(rounds):
        rng.shuffle(names)
        yield from names


def measure(model, rounds):
    def encode(name):
        return model.encode([CASES[name][0]], queries=True)[0]

    reference = {name: encode(name).tolist() for name in schedule(1)}
    samples = []
    order = list(schedule(rounds))
    cpu, start = process_time(), perf_counter()
    for name in order:
        t = perf_counter()
        encode(name)
        samples.append((perf_counter()-t)*1000)
    seconds = perf_counter()-start
    used = process_time()-cpu
    return dict(latency_ms=stats(samples), cpu_ms_per_query=round(1000*used/len(order), 3),
                mean_cores=round(used/seconds, 3),
                peak_process_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024, 1),
                samples_ms=samples, vectors=reference)


def min_cosine(a, b):
    if a.keys() != b.keys() or not a:
        raise ValueError("Different question sets")
    def cosine(k):
        x, y = np.asarray(a[k]), np.asarray(b[k])
        return float((x @ y)/(np.linalg.norm(x)*np.linalg.norm(y)))
    return min(cosine(k) for k in a)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rounds", type=int, default=30)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--worker", type=int, choices=[0, 1, 2, 4], help=argparse.SUPPRESS)
    args = p.parse_args()
    if args.rounds < 1 or args.out.exists():
        p.error("Use positive rounds and a new destination")
    if args.worker is not None:
        import torch
        if args.worker:
            torch.set_num_threads(args.worker)
        result = measure(LocalEmbeddings(offline=True), args.rounds)
        result.update(threads=torch.get_num_threads(), torch_version=str(torch.__version__),
                      interop_threads=torch.get_num_interop_threads())
        with args.out.open("x") as f:
            json.dump(result, f, allow_nan=False)
        return
    args.out.mkdir(parents=True)
    rows = {}
    for label, threads in (("default_start", 0), ("one", 1), ("two", 2),
                           ("four", 4), ("default_end", 0)):
        path = args.out / (label + ".json")
        subprocess.run([sys.executable, "-m", "evaluation.profile_embeddings",
                        "--worker", str(threads), "--rounds", str(args.rounds),
                        "--out", str(path)], check=True)
        result = json.loads(path.read_text())
        vectors = result.pop("vectors")
        result.pop("samples_ms")
        if not rows:
            ref = vectors
        result["min_cosine_to_default"] = round(min_cosine(ref, vectors), 9)
        rows[label] = result
        print(label, result, flush=True)
    with (args.out / "summary.json").open("x") as f:
        json.dump(dict(model=MODEL, rounds=args.rounds, available_cpus=len(os.sched_getaffinity(0)),
                       runs=rows), f, indent=2, allow_nan=False)


if __name__ == "__main__":
    main()
