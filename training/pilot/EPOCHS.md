# Multi-epoch QLoRA experiments

Start the activated tracking service as described in TRACKING.md. From the
backend directory with the QLoRA environment active, check the GPU path first.

```bash
D="$HOME/LangGraph-Experiments/tool-plans"
HF_HUB_OFFLINE=1 python -m evaluation.plan_probe "$D/dataset-v1" "$D/format-v1.json" \
    --integration --mlflow-port 5000 --out "$D/integration-v1.json"
```

The integration-only run uses eight training cases from the memorisation
diagnostic and one validation example per action. Expect steps 0, 1, 2,
two adapter directories and no selection. This is a wiring test.
Do not use its metrics to claim generalisation.

## Full experiment

After checking the short run on suitable hardware, use a separate output.

```bash
HF_HUB_OFFLINE=1 python -m evaluation.plan_probe "$D/dataset-v1" "$D/format-v1.json" \
    --epochs 5 --patience 2 --mlflow-port 5000 --out "$D/epochs-v1.json"
```

Omit the port for JSON-only operation. The full run shuffles 80 training
examples each epoch using seeds starting at 17. Ten updates per epoch
share one optimizer. It evaluates all 80 training and 20 validation prompts
before training and after each epoch with dropout disabled. Each evaluation
uses both teacher-forced loss and greedy generation, which adds substantial
runtime. No test examples are read and no tool calls are executed.

Compare train_loss_example_mean with validation_loss_example_mean.
Track validation_exact, validation_exact_compare, validation_unnecessary_count,
validation_invalid_on_stop_count and validation_false_stop_count separately.
Peak memory readings are cumulative. fit_seconds excludes evaluation.

Stop after two consecutive epochs without strictly lower validation example
loss by default. Rank the base and all completed epochs by validation exact
accuracy, then fewer unnecessary valid calls, then lower validation example
loss. An exact tie keeps the earlier candidate. Inspect per-action errors
before considering any use. Selection is an experiment result only.

The output JSON contains history and selection. The sibling .epochs directory
contains progress.json and one scores.json per epoch. Epoch zero denotes the
original base. Later directories contain separate PEFT adapters for inference.
Optimizer state is not saved. Use fresh output names for retries. If tracking
fails, check the JSON report and completed epoch directories. MLflow receives
metrics and parameters only. Keep generated reports and weights out of Git.
