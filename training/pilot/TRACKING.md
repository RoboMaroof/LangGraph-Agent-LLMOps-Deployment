# Local MLflow report import

Use a dedicated environment for tracking. This command only needs the original
dataset-v1 folder and the pilot-v1, replay-v1, loss-audit-v1 and
memorize-curve-v1 JSON reports. No model weights or GPU are required.
From backend, run the following commands with a fresh environment path.

```bash
D="$HOME/LangGraph-Experiments/tool-plans"
V="$HOME/LangGraph-Experiments/environments/ft17-tracking"
S="$HOME/LangGraph-Experiments/mlflow-ft17"
python -m evaluation.plan_tracking "$D"
python -m venv "$V"
"$V/bin/python" -m pip install -r ../training/pilot/requirements-tracking.txt
"$V/bin/python" -m pip check
"$V/bin/python" -m evaluation.plan_tracking "$D" --store "$S"
cd "$S"
source "$V/bin/activate"
MLFLOW_ENABLE_TELEMETRY=false "$V/bin/mlflow" ui --backend-store-uri "sqlite:///$S/runs.db" --host 127.0.0.1 --port 5000 --workers 1
```

Open http://127.0.0.1:5000 and choose Qwen tool planning. Import one process
at a time. Repeating the same import reuses finished runs by content digest.
Keep the SQLite database and artifacts directory together at the same absolute path.
MLflow timestamps reflect import time. The step axis counts optimizer updates.

- pilot-v1 has matched train and validation loss at steps 0 and 10. Plot
  train_loss_example_mean with validation_loss_example_mean. Check validation_exact
  and validation_exact_compare separately. The artifact validation-pairs.json
  contains case IDs, action labels, losses and correctness flags.
- memorize-curve-v1 uses seen_ metrics for the eight repeated training prompts.
  Compare seen_exact_compare with seen_exact_unsupported and seen_exact_clarify.
- fit_loss measures each update's batch before the weight change. Its examples
  vary across pilot updates. Avoid interpreting it as full-split evaluation loss.

The importer records selected parameters, numerical metrics and case summaries.
It does not log prompts, raw completions, weights or full input reports.
This is retrospective tracking. Live tracking is optional.

## Optional live pilot

Keep the activated tracking server running. From backend in a second terminal,
run `python -m evaluation.plan_live --port 5000` to add one connection-check
run to the existing experiment. It sends a test metric and loads no weights.
Each check creates a new labelled run. It is excluded from historical imports.

For a fresh one-epoch GPU experiment in the QLoRA environment, use a new
output name and add `--mlflow-port 5000` to the original pilot command.

```bash
D="$HOME/LangGraph-Experiments/tool-plans"
HF_HUB_OFFLINE=1 python -m evaluation.plan_probe "$D/dataset-v1" "$D/format-v1.json" \
    --pilot --mlflow-port 5000 --out "$D/pilot-live-v1.json"
```

This mode sends parameters, step metrics and matched split losses directly
to the local server. It evaluates training and validation losses before and
after fitting. The two extra passes over 100 examples add GPU work. Adapter
weights and raw generations stay local outside MLflow. The server must
remain available. An HTTP failure interrupts this opt-in mode and the JSON
report retains progress. Check run status if the server stopped unexpectedly.
Existing untracked commands continue to work without a tracking server.
