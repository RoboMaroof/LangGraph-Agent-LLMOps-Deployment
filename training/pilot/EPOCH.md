# One-epoch QLoRA pilot

The laptop preflight passed under Conda Python 3.10.22 with bitsandbytes 0.48.2 and torch 2.7.0+cu126. The two-update test used 16 long examples, 1,843,200 trainable parameters, 4568 MiB peak PyTorch allocation and 5228 MiB peak reservation on an RTX 3060 Laptop GPU. It discarded its updates. The separate experiment below starts from the pinned original weights.

From backend in the same environment, after the smoke test passes, use a fresh output name.

```bash
D="$HOME/LangGraph-Experiments/tool-plans"
HF_HUB_OFFLINE=1 python -m evaluation.plan_probe "$D/dataset-v1" "$D/format-v1.json" --pilot --out "$D/pilot-v1.json"
```

Train on all 80 examples in seeded shuffled order. Each of ten AdamW updates averages eight per-example mean losses. The frozen quantized base uses checkpointing and rank-8 query/value adapters. Compare greedy generations with adapters disabled before training and enabled afterwards. The 20 validation cases have four examples per action, including eight stop cases. Inference uses only system, tools and question. No generated tool runs. Exactly one wrapped JSON tool call and EOS are required within 96 generated tokens. Invalid stop outputs are separate from accepted unnecessary proposals.

The report includes both sets of raw generations. The sibling .adapter directory contains the trained adapter only. The final evaluation uses the in-memory adapter. Reload verification and independent testing remain separate tasks. If generation or saving fails, preserve the report and any output directory for diagnosis. Do not tune on the reserved split or compare these scores directly to Ollama's different 24 cases. A completed pilot does not establish quality improvement.
