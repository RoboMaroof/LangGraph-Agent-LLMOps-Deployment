"""Compare per-request mean timings from the existing FT17 runtime reports."""
import argparse
import json
import math
from pathlib import Path
from statistics import mean

from evaluation.ft17_benchmark import CASES
from evaluation.ft17_concurrency import schedule
from evaluation.ft17_runtime import ORDER


def components(row):
    ms = row["ms"]
    client = row["client_ms"]
    if row["failures"] or not all(math.isfinite(v) and v >= 0 for v in [client, *ms.values()]):
        raise ValueError("Invalid or failed sample")
    search = CASES[row["case"]][2] > 0
    if search != ("embed" in ms) or search != ("retrieve" in ms):
        raise ValueError("Unexpected retrieval path")
    embed, retrieve = ms.get("embed", 0), ms.get("retrieve", 0)
    return dict(client=client, lock=ms["lock"], embed=embed, retrieve=retrieve,
                interpret=ms["interpret"], resolve=ms["resolve"],
                graph_other=ms["graph"] - embed - retrieve - ms["interpret"] - ms["resolve"],
                outside=client - ms["graph"] - ms["lock"])


def analyze(folder, workers, rounds):
    expected = list(schedule(rounds))
    if not expected:
        raise ValueError("Empty schedule")
    groups = {key: {"native": [], "docker": []} for key in ("all", "search", "no_search")}
    for i, label in enumerate(ORDER, 1):
        block = json.loads((folder / f"{workers}-{i}-{label}.json").read_text())
        rows = block["samples"]
        if (block["workers"] != workers or [r["case"] for r in rows] != expected
                or block["warmup"]["failures"] or block["overall"]["failures"]):
            raise ValueError(f"Unexpected or failed block {workers}-{i}-{label}")
        for row in rows:
            parts = components(row)
            key = "search" if "embed" in row["ms"] else "no_search"
            groups[key][label].append(parts)
            groups["all"][label].append(parts)
    result = {}
    for key, group in groups.items():
        table = {}
        for field in group["native"][0]:
            a, b = (mean(r[field] for r in group[k]) for k in ("native", "docker"))
            table[field] = [round(x, 3) for x in (a, b, b-a)]
        result[key] = dict(n_per_runtime=len(group["native"]), mean_ms=table)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    path = parser.parse_args().folder
    config = json.loads((path / "summary.json").read_text())
    if config["seed"] != 17:
        parser.error("Expected runtime-v1 seed 17")
    for clients in (1, 4):
        for group, data in analyze(path, clients, config["rounds"]).items():
            print(clients, "clients", group, "n per runtime", data["n_per_runtime"])
            print("Mean ms [native, Docker, Docker minus native]", data["mean_ms"])
