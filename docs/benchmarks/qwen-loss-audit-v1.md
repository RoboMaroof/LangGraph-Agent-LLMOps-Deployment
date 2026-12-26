# One-epoch Qwen tool planning loss audit

The same pinned Qwen2.5 3B model was evaluated with the saved adapter disabled
and enabled. Dropout was disabled and only target tokens including the end
token contributed to loss. The repeated eight-example experiment is separate.

| Split | Examples | Target tokens | Example mean, base | Example mean, tuned | Token mean, base | Token mean, tuned |
|---|---:|---:|---:|---:|---:|---:|
| Train | 80 | 1600 | 0.8230 | 0.4893 | 0.6461 | 0.3929 |
| Validation | 20 | 400 | 0.7197 | 0.3771 | 0.5628 | 0.3051 |

Validation minus training example loss moved from -0.1033 to -0.1122.
Both losses decreased. The validation split had lower loss even before tuning.
Two observations cannot establish when overfitting begins.

| Validation target | Base loss | Tuned loss | Base exact | Tuned exact |
|---|---:|---:|---:|---:|
| Ask | 1.17281 | 0.23399 | 0/4 | 0/4 |
| Clarify | 1.31607 | 1.06209 | 0/4 | 0/4 |
| Compare | 0.04107 | 0.04837 | 2/4 | 0/4 |
| Review | 0.00223 | 0.00332 | 4/4 | 4/4 |
| Unsupported | 1.06634 | 0.53771 | 0/4 | 0/4 |

All 14 validation cases with lower loss remained incorrect. Cases 9 and 20
changed from correct comparisons to invalid ask calls. None became exact.
Teacher forcing supplies correct preceding tokens. Greedy decoding follows
the model's own prior choices. One incorrect decision can invalidate a call
even if the average loss over 39 comparison tokens is low.

For the next run, record both losses, exact calls by action, unnecessary
calls and false stops at every epoch. Keep the base as a candidate. With
only four validation prompts per action drawn from one held-out pattern
family, treat findings as diagnostic. Leave the final test split sealed.

## Reproduction

From backend, point D to the directory containing dataset-v1, pilot-v1.json,
replay-v1.json and loss-audit-v1.json. The cross-check runs on CPU.

```bash
python -m evaluation.plan_pairs "$D"
```
