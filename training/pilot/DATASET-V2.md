# Tool planning V2

This synthetic development experiment starts with Qwen2.5-3B-Instruct. It keeps
the V1 tool schema, learning rate, rank and optimizer. No proposed call executes.
The default V1 paths still require V1 digests. V2 requires an explicit flag.

From backend in the repository, use fresh paths.

```bash
D="$HOME/LangGraph-Experiments/tool-plans"
poetry run python -m evaluation.plan_dataset_v2 --out "$D/dataset-v2"
poetry run python -m evaluation.plan_bundle "$D/dataset-v2" --v2 --out "$D/local-v2.zip"
```

The provided notebook expects the supplied archive by hash. A rebuilt ZIP can
have a different digest due to file timestamps. Use the supplied ZIP for Colab.
For a local check from backend in the QLoRA environment run

```bash
python -m evaluation.plan_format "$D/dataset-v2" --v2 --revision aa8e72537993ba99e69dfaafa59ed015b17504d1 --out "$D/format-v2.json"
python -m evaluation.plan_probe "$D/dataset-v2" "$D/format-v2.json" --v2 --out "$D/preflight-v2-data.json"
```

## Design and limitations

Eight wording families train the model, two other families provide validation.
Each family has 12 examples for each of ask, compare, review, clarify and
unsupported. Some slots and short phrases intentionally recur. A pair ID groups
two opposite comparisons and a prohibited request, or an FT17 lookup and its
missing-variant counterpart. Other IDs are singletons. Only the question and
target enter the model. Neither split contains the original test file.

Check individual examples before training. These are templated routing labels,
not evidence of correct answers from downstream tools. Only two held-out
families limit conclusions about generalisation. Evaluate both directions
together. Count false stops, unnecessary calls, invalid plans and reversals.
Inspect paired scores before enabling any dispatch. Keep V1 test data sealed.
The V1 and V2 validation sets differ. Compare against the V2 epoch-zero base.
An adapter comparison needs both adapters scored on identical prompts.

Each full epoch takes 60 updates. The notebook starts with two epochs and
evaluates 600 examples at each checkpoint. This is a pilot with a larger
update budget per epoch. A loss minimum need not maximise exact match.
Download reports and adapters before ending the session. No optimizer resume.
