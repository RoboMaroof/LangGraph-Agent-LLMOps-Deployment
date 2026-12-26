# Planning dataset pilot

## Motivation

On Ollama 0.6.2, qwen2.5:3b-instruct (357c53fb659c) returned 20/24 valid native proposals, 13 correct raw names, 12 valid correct routes and 11 exact plans. The development cases split into 7/8 comparisons, 1/4 FT17, 3/3 note review, 0/5 clarification and 0/4 unsupported. Q02 reversed C to A. Eight accepted calls were unnecessary and one stop case was invalid. Median latency over all attempts was 1219.54 ms. The eight targeted challenges scored zero exact, five unnecessary and three invalid (two multiple calls and one argument value). Median was 1362.155 ms. These measured results apply to these fixtures only.

Native proposals improved over full structured generation (2/24 exact), with the same raw name count (13/24). Lexical rules scored 21/24 overall but only 5/8 comparisons. Native calling changes the endpoint, instructions and schema together. Keep dispatch disabled.

## Building the pilot

From backend run the following in a fresh directory.

```bash
poetry run python -m evaluation.plan_dataset --out ~/LangGraph-Experiments/tool-plans/dataset-v1
```

The output contains 80 training, 20 validation and 20 reserved test examples, equally divided among five actions. The pilot is for reviewing labels and testing a future training pipeline. It is too small to estimate deployment performance. The reserved examples are authored in source and are not a blind external test.

Training uses four groups of patterns, validation a fifth, and test separate phrasings. Families are manually assigned. The audit rejects cross-split family IDs, normalised prompt duplicates within the pilot or against the 32 existing questions, and invalid native targets. It does not detect every paraphrase or certify that a structurally valid label is correct.

Each JSONL row has question, family and target. Supply only the question as user text. Keep family out of the model input. Use the manifest system prompt and function definitions for context. Target is a function name with an argument object for later conversion to the selected model's training template. Do not feed these files directly to a trainer. No training or model download occurs.

Before training, review training labels for direction, product, scope, approval and insufficient evidence. Use validation for tuning. Reserve the test questions until the evaluation protocol and model candidates are frozen. Compare split digests and archive the manifest with each experiment. Keep generated data outside the repository. Use only fictional data.
