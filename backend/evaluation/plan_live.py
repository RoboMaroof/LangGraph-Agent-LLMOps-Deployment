"""Optional loopback MLflow logging for the one-epoch pilot."""
import argparse
import http.client
import json
import time
from contextlib import contextmanager
from urllib.parse import urlencode

from evaluation import plan_tracking


def request(port, path, payload):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    url = "/api/2.0/mlflow/" + path
    try:
        if path == "experiments/get-by-name":
            conn.request("GET", url + "?" + urlencode(payload))
        else:
            conn.request("POST", url, json.dumps(payload, allow_nan=False),
                         {"Content-Type": "application/json"})
        response = conn.getresponse()
        body = response.read()
        if response.status != 200:
            raise RuntimeError(f"{path} HTTP {response.status}: {body[:300]!r}")
        return json.loads(body or b"{}")
    finally:
        conn.close()


def now():
    return int(time.time() * 1000)


@contextmanager
def session(port, name, params, result):
    def call(path, **fields):
        return request(port, path, fields)

    exp = call("experiments/get-by-name", experiment_name="Qwen tool planning")["experiment"]
    info = call("runs/create", experiment_id=exp["experiment_id"], run_name=name,
                start_time=now(), tags=[dict(key="source", value=name)])["run"]["info"]
    rid = info["run_id"]
    result["mlflow_run_id"] = rid
    print("MLflow run", rid, flush=True)

    def log(step, metrics):
        stamp = now()
        call("runs/log-batch", run_id=rid, metrics=[
            dict(key=k, value=float(v), timestamp=stamp, step=step) for k, v in metrics.items()])

    try:
        call("runs/log-batch", run_id=rid, params=[dict(key=k, value=str(v)) for k, v in params.items()])
        yield log
    except BaseException:
        try:
            call("runs/update", run_id=rid, status="FAILED", end_time=now())
        except Exception as err:
            print("Could not close MLflow run", rid, err)
        raise
    else:
        call("runs/update", run_id=rid, status="FINISHED", end_time=now())


def measure(log, step, report, model, tok, spec, groups, dtype):
    from evaluation import plan_loss
    metrics = plan_tracking.generated(report["rows"], "validation_")
    for split in ("train", "validation"):
        totals = plan_loss.measure(model, tok, spec, groups[split], dtype)["overall"]
        for key in ("example_mean", "token_mean"):
            metrics[split + "_loss_" + key] = totals[key]

    log(step, metrics)
    return metrics


def check(port):
    result = {}
    with session(port, "connection-check", {"purpose": "transport-only"}, result) as log:
        log(0, {"connection_ok": 1})
    print("Finished connection check. No model was loaded.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create one labelled MLflow connection check")
    parser.add_argument("--port", type=int, default=5000)
    check(parser.parse_args().port)
