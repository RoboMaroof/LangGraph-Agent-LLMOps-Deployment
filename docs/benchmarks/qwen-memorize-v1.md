# Qwen2.5 3B tool planning on a repeated batch

This diagnostic asks whether a fresh adapter can learn eight selected training prompts.
No tools were executed. Validation and test prompts were excluded from scoring.

The first run used the pilot configuration with rank 8, alpha 16, q/v projections,
learning rate 5e-5, NF4 weights and BF16 compute. Each of ten updates accumulated
one example at a time over the same eight prompts, in replay sample order
1, 3, 5, 8, 12, 13, 16, 19.

| Measure | Base | After 10 updates |
|---|---:|---:|
| Valid calls | 5/8 | 7/8 |
| Valid and correctly routed | 3/8 | 4/8 |
| Exact plans | 2/8 | 4/8 |
| Correct stop decisions | 0/3 | 0/3 |
| Valid unnecessary calls | 2/3 | 3/3 |
| Multiple calls | 1/8 | 0/8 |

Case 13 corrected B to A direction. Case 16 chose ask for FT17.
Case 3 still supplied an extra question argument. Case 8 became a valid ask
despite the missing variant. Cases 12 and 19 failed to stop on release or
approval requests. Case 12 also substituted B to C for A to B.

Mean example loss decreased from 0.9376 to 0.5273 across the first and tenth
training batches. These losses precede their respective optimizer updates.
The three stop cases contributed 93.7% of the tenth batch loss.
Optimizer steps took 142.578 seconds in total on an RTX 3060 Laptop GPU.
Peak allocated and reserved GPU memory were 4573 and 5576 MiB respectively.

## Duration experiment

From backend in the training environment, with D pointing to the experiment directory, run

```bash
HF_HUB_OFFLINE=1 python -m evaluation.plan_probe "$D/dataset-v1" "$D/format-v1.json" \
    --curve --out "$D/memorize-curve-v1.json"
```

The run starts fresh and scores at steps 0, 10, 20 and 30. Compare the first
ten updates and predictions to the original diagnostic before interpreting changes.
Track exact cases, stop decisions, unfinished generations and repeated calls.
No adapter is saved. A perfect score would demonstrate fitting these selected examples.
Generalisation requires a separate evaluation.
