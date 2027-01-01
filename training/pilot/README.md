# Qwen formatting preflight

Use a separate Python 3.10 environment for requirements-format.txt. From backend run the following with that interpreter.

```bash
python -m evaluation.plan_format ~/LangGraph-Experiments/tool-plans/dataset-v1 --out ~/LangGraph-Experiments/tool-plans/format-v1.json
```

The first run requests only tokenizer_config.json and tokenizer.json from Qwen/Qwen2.5-3B-Instruct. No weights, GPU, model execution or training are needed. A missing PyTorch warning is expected. Reproduce a run with --revision followed by the reported commit and a fresh output path.

This pilot requires the original dataset manifest and checks train and validation hashes. It does not open the reserved test file. It checks that each generation prompt is a token prefix of the completed dialogue. Only the function call and end token receive labels. It parses the rendered call back to the expected target. No truncation is allowed. The output reports how many sequences would exceed several candidate limits.

Use observed lengths to design a separate GPU memory trial. A successful audit proves neither label quality nor GPU feasibility. The training template may differ from the Ollama deployment template. Check serving parity separately.
