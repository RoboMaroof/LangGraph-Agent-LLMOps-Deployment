# Portable Qwen pilot

Extract into a new directory. The archive omits model weights, the test split,
saved predictions, adapters, private paths and the MLflow database. The manifest
includes counts and digests for the original splits. Run from the extracted root.

Use a fresh Python 3.10 environment on a compatible NVIDIA host. These commands
match the laptop's CUDA wheel selection. Verify driver compatibility on the host.
Initial setup needs internet access and permission to download the model.

```bash
sha256sum -c SHA256SUMS
python -m pip install torch==2.7.0 --index-url https://download.pytorch.org/whl/cu126
python -m pip install -r requirements-probe.txt
python -m pip check
python -m evaluation.plan_format dataset-v1 --revision aa8e72537993ba99e69dfaafa59ed015b17504d1 --out format.json
python -m evaluation.plan_probe dataset-v1 format.json --out preflight.json
python -m evaluation.plan_probe dataset-v1 format.json --integration --out integration.json
```

Inspect integration.json and the two saved adapters before the full run.
Use a persistent output path so that checkpoints survive VM termination.
The example below expects a writable persistent directory in OUT.

```bash
python -m evaluation.plan_probe dataset-v1 format.json --epochs 5 --patience 2 --out "${OUT:?set OUT}/epochs-v1.json"
```

These commands write local JSON. A remote host cannot reach the laptop's
localhost MLflow service by default. No server is needed. The adapters do
not include optimizer state. Use new output names if repeating an experiment.
