"""Compare matching FT17 benchmark schedules using paired workload groups."""
import argparse
import json
from pathlib import Path
from statistics import mean

from evaluation.ft17_benchmark import stats


def summarize(run, search):
    rows = [r for r in run["samples"] if ("embed" in r["ms"]) == search]
    if not rows:
        raise ValueError("Missing workload group")
    return (stats(r["client_ms"] for r in rows)["p95"],
            round(mean(r["ms"]["lock"] for r in rows), 3))


def validate(report):
    runs = report["runs"]
    if [r["workers"] for r in runs] != [1, 2, 4]:
        raise ValueError("Incomplete run")
    for r in runs:
        if len(r["samples"]) != 10 * report["rounds"] or len(r["warmup_samples"]) != 10:
            raise ValueError("Incomplete samples")
        if any(x["status"] != 200 or x["failures"] for x in r["warmup_samples"] + r["samples"]):
            raise ValueError("Resolve failed checks before comparing performance")
    return runs


def compare(before, after):
    output = []
    for old, new in zip(validate(before), validate(after), strict=True):
        def schedule(run):
            return [(r["case"], r["expected"], "embed" in r["ms"]) for r in run["samples"]]
        if schedule(old) != schedule(new):
            raise ValueError("Different workloads or retrieval routes")
        output.append(f'{old["workers"]} clients | passed/s {old["passed_per_second"]} -> {new["passed_per_second"]}')
        for search in (False, True):
            x, y = summarize(old, search), summarize(new, search)
            label = "search" if search else "no search"
            output.append(f"  {label} | client p95 ms {x[0]} -> {y[0]} | mean lock ms {x[1]} -> {y[1]}")
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    args = parser.parse_args()
    for line in compare(*(json.loads(p.read_text(encoding="utf8")) for p in (args.baseline, args.candidate))):
        print(line)
