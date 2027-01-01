"""Import existing local reports into SQLite-backed MLflow without GPU packages."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path

from evaluation import plan_pairs, plan_pilot, plan_memorize, plan_format


def history(data):
    points = {}
    for step, u in enumerate(data["updates"], 1):
        if u["step"] != step:
            raise ValueError("Nonsequential update")
        points[step] = {"fit_" + k: u[k] for k in ("loss", "grad_norm", "seconds")}
        if any(not math.isfinite(v) or v < 0 for v in points[step].values()):
            raise ValueError("Invalid update metric")
    return points


def generated(rows, prefix):
    scores = plan_pilot.summary(rows)
    n = scores["n"]
    result = {prefix + key: scores[key] / n for key in ("valid", "exact", "route_correct")}
    for key in ("unnecessary", "invalid_on_stop"):
        result[prefix + key + "_count"] = scores[key]
    for action, hits in scores["exact_by_action"].items():
        count = sum(r["gold"]["name"] == action for r in rows)
        if count:
            result[prefix + "exact_" + action] = hits / count
    return result


def prepare(folder):
    pairs = plan_pairs.compare(folder)
    audit, pilot, curve = [json.loads((folder / (name + "-v1.json")).read_text())
                            for name in ("loss-audit", "pilot", "memorize-curve")]
    points = history(pilot)
    if len(points) != 10:
        raise ValueError("Expected ten pilot updates")
    for step, phase, source in ((0, "base", "before"), (10, "pilot", "after")):
        p = points.setdefault(step, {})
        for split in ("train", "validation"):
            block = audit[phase][split]["overall"]
            for k in ("example_mean", "token_mean"):
                p[split + "_loss_" + k] = block[k]
        p.update(generated(pilot[source]["rows"], "validation_"))
    sample = plan_memorize.select(plan_format.load_data(folder / "dataset-v1")[1]["train"])
    if (curve["status"] != "memorization_diagnostic_completed" or curve["split"] != "train"
            or curve["sample_ids"] != list(plan_memorize.IDS) or len(curve["updates"]) != 30
            or any(curve[k] != pilot[k] for k in ("model", "revision", "manifest"))):
        raise ValueError("Unexpected diagnostic")
    diagnostic = history(curve)
    for step, report in ((0, curve["before"]), (10, curve["intermediate"]["10"]),
                         (20, curve["intermediate"]["20"]), (30, curve["after"])):
        for row, ref in zip(report["rows"], sample, strict=True):
            prediction = plan_pilot.parse(row["raw"]) if row["ended"] else None
            if (row["question"] != ref["question"] or row["gold"] != ref["target"]
                    or prediction != row["prediction"] or row["exact"] != (prediction == ref["target"])):
                raise ValueError("Diagnostic case mismatch")
        diagnostic.setdefault(step, {}).update(generated(report["rows"], "seen_"))
    runs = []
    for name, data, metrics, count in (("pilot-v1", pilot, points, 80),
                                       ("memorize-curve-v1", curve, diagnostic, 8)):
        params = {k: data[k] for k in ("model", "revision", "manifest", "gpu", "dtype", "accumulation", "trainable")}
        params.update(data["versions"], training_examples=count)
        if count == 80:
            params["adapter_sha256"] = audit["adapter_sha256"]
        run = dict(name=name, params=params, metrics=metrics)
        if count == 80:
            run["pairs"] = pairs
        runs.append(run)
    return runs


def publish(client, experiment, run):
    digest = hashlib.sha256(json.dumps(run, sort_keys=True, allow_nan=False).encode()).hexdigest()
    found = client.search_runs([experiment], filter_string=f"tags.report_hash = '{digest}' AND attributes.status = 'FINISHED'")
    if found:
        return "existing", found[0].info.run_id
    rid = client.create_run(experiment, run_name=run["name"], tags={"report_hash": digest,
                            "source": "offline-report-import"}).info.run_id
    try:
        for k, v in run["params"].items():
            client.log_param(rid, k, v)
        for step, point in sorted(run["metrics"].items()):
            for k, value in point.items():
                client.log_metric(rid, k, value, step=step)
        if "pairs" in run:
            client.log_dict(rid, run["pairs"], "validation-pairs.json")
        client.set_terminated(rid)
    except Exception:
        client.set_terminated(rid, status="FAILED")
        raise
    return "created", rid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--store", type=Path, help="Local directory. Omit for a dry run.")
    args = parser.parse_args()
    runs = prepare(args.folder)
    for run in runs:
        print(run["name"], "last step", max(run["metrics"]), run["metrics"][max(run["metrics"])])
    if args.store:
        root = args.store.resolve()
        root.mkdir(parents=True, exist_ok=True)
        os.environ["MLFLOW_ENABLE_TELEMETRY"] = "false"
        from mlflow import MlflowClient
        uri = "sqlite:///" + str(root / "runs.db")
        client = MlflowClient(tracking_uri=uri)
        name = "Qwen tool planning"
        exp = client.get_experiment_by_name(name)
        eid = exp.experiment_id if exp else client.create_experiment(name, artifact_location=(root / "artifacts").as_uri())
        for run in runs:
            print(run["name"], *publish(client, eid, run))
        print("Tracking URI", uri)


if __name__ == "__main__":
    main()
