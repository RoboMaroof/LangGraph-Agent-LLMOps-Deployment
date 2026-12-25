# FT17 | Does the selector follow the source when notes move?

24 December 2026 · Latest confirmed commit c0a3113 · 12 fictional cases, 72 local Ollama calls

**Decision.** Neither tested configuration qualifies for automatic approval selection or as a fallback when the rules withhold. Keep the engineering application unchanged. Use the models as experimental baselines only.

Each model saw each case in original order, with a one-line cyclic rotation, and with the original order repeated. The first prompt always used the original order. The other two were presented in seeded random order. We remapped each displayed line to its original source before checking correctness. Six cases had a unique approved line and six required withholding. No invalid responses occurred.

| Model and prompt | Order | Exact /12 | Correct positive /6 | Missed /6 | Wrong line /6 | False release /6 |
|---|---|---:|---:|---:|---:|---:|
| Gemma 2 2B, schema | Original | 7 | 1 | 5 | 0 | 0 |
| Gemma 2 2B, schema | Rotated | 8 | 2 | 4 | 0 | 0 |
| Gemma 2 2B, schema | Repeat | 7 | 1 | 5 | 0 | 0 |
| Gemma 3 1B, examples + schema | Original | 4 | 3 | 0 | 3 | 5 |
| Gemma 3 1B, examples + schema | Rotated | 5 | 3 | 0 | 3 | 4 |
| Gemma 3 1B, examples + schema | Repeat | 4 | 3 | 0 | 3 | 5 |

## Paired findings

- Gemma 3 selected in both orders on ten cases. All ten kept the displayed position and changed the source. One case switched to withholding and one withheld both times. On the direct case, moving the approved 4.0 mm requirement to line 2 left the model selecting the prototype measurement of 4.3 mm at line 1. Its 3/6 correct positives in each order were entirely different cases.
- Gemma 2 withheld twice on nine cases. It selected the replacement in superseded only in the original order, and selected synonym and approved only after rotation. All selections were displayed at line 2. No pair contained two selections, so position consistency conditional on two selections is undefined.
- Neither configuration found the correct positive source in both orders on any of the six positive cases. Both reproduced 12/12 original decisions on immediate repeat. Compared with the earlier ablation, the original decision changed on proposal for Gemma 2 and on observation, withdrawn and conflict for Gemma 3. Within-run agreement does not establish across-run reproducibility.

These are small development results. Changing line order changes both position and numeric label. We cannot isolate their separate effects or rank the model families independently of the different prompts. The cases are snapshots whose intended meaning survives reordering. Do not reorder real chronological notes without confirming that assumption.

## Next comparison

Run Qwen2.5 3B Instruct under each of the two prompt settings, with the same cases, rotation and scoring. Inspect correct evidence across both orders, false releases, wrong lines, invalid outputs and repeat differences. Re-evaluate on independent notes before any integration.
