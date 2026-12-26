# Qwen 3B GPU feasibility

The laptop format check passed for 80 training and 20 validation rows at revision aa8e72537993ba99e69dfaafa59ed015b17504d1. The longest rows were 682 and 684 tokens respectively. All exceed 512. Use actual lengths under a 768-token ceiling, with no truncation. Regenerate the audit if the prompt, template or schema changes.

## Local setup

Use Python 3.10 on Linux in a fresh virtual environment outside the project. From backend, with that environment active, run

```bash
python -m pip install torch==2.7.0 --index-url https://download.pytorch.org/whl/cu126
python -m pip install -r ../training/pilot/requirements-probe.txt
python -m pip check
D="$HOME/LangGraph-Experiments/tool-plans"
python -m evaluation.plan_probe "$D/dataset-v1" "$D/format-v1.json" --out "$D/preflight-v1.json"
```

Default mode verifies the dataset, tokenizer, CUDA and NF4 kernels. No model weights are requested. A preflight pass alone cannot establish training feasibility. Check the CUDA environment if the kernel fails. A driver or dependency error is not evidence of insufficient VRAM.

## Optional two-update smoke test

After preflight passes, make sure disk space and GPU memory are available. This step downloads the original model weights on first use. Run it separately.

```bash
python -m evaluation.plan_probe "$D/dataset-v1" "$D/format-v1.json" --smoke --out "$D/smoke-v1.json"
```

The probe tests only one GPU, no CPU offload, NF4 with double quantization, checkpointing, rank 8 query and value adapters and AdamW. It performs two optimizer updates using eight individual sequences each, starting with the longest training row. Updates are discarded. No test-set reads, serving changes or checkpoint uploads. A pass checks finite loss and gradients and a nonzero adapter update. It cannot establish generalisation, sustained throughput, checkpoint capacity or improvement over the baseline. Peak PyTorch reservation excludes non-PyTorch GPU use.

## Moving the probe

If the GPU runs out of memory or sustained speed is impractical, use a separate Linux NVIDIA GPU environment on Colab or EC2. Prefer a 16 GiB or larger GPU for extra headroom. Confirm budget and availability before provisioning. Use a compatible CUDA build of the same torch version and run preflight again. Record package versions, GPU and precision. Differences in compute dtype or kernels can change results.

Only the evaluation package files plan_format.py and plan_probe.py, both requirements files, format-v1.json, and dataset-v1/{manifest.json,train.jsonl,validation.jsonl} are needed. Preserve the backend/evaluation and training/pilot layout. Omit the test split and private materials. Change D to the new data directory. Use fresh report names for each run. Save reports before ending a cloud session and remove billable resources after use.
