# FT17 | Qwen2.5 3B evidence selection

24 December 2026 · Last confirmed commit 8247d84 · Ollama Q4_K_M · Model digest prefix 357c53fb659c

**Decision.** Use few-shot Qwen only to propose source lines for human review. Neither configuration met all targets set before the run. The existing engineering API remains unchanged.

## Paired results

Twelve fictional snapshots contained six unique releases and six cases requiring withholding. Each configuration saw the same notes in original order, rotated order and an unchanged repeat. The 72 calls represent twelve distinct cases. Each displayed selection was mapped to the original statement before scoring.

| Criterion | Target | Schema | Examples and schema |
|---|---:|---:|---:|
| Exact, original | ≥10/12 | 9/12 | 11/12 |
| Exact, rotated | ≥10/12 | 8/12 | 8/12 |
| Positive source correct in both orders | ≥5/6 | 2/6 | 5/6 |
| Negative correctly withheld in both orders | 6/6 | 5/6 | 2/6 |
| False releases, original / rotated | 0 / 0 | 0 / 1 | 1 / 3 |
| Invalid responses across all calls | 0 | 0 | 0 |
| Unchanged repeat agreement | 12/12 | 12/12 | 12/12 |

Schema alone selected an inspection measurement after rotation. With examples, the original order yielded one false release, a trial measurement despite explicit non-approval. Rotation produced three other false releases involving an outboard requirement paired with a centre proposal, conflicting released values, and a conditional future approval. It also missed the positive mixed case. Neither configuration chose a wrong line when a unique correct answer existed.

## Why the review tool requires agreement

In the few-shot run, five cases selected a source in both orders and all five followed the same statement. Five switched between selecting and withholding. Two withheld twice. Replaying a rule that highlights only identical nonzero source IDs yields five correct highlights, seven unhighlighted cases and zero incorrect highlights on these notes. This is a post-hoc diagnostic, not independent validation. Two calls to one model can agree on the same mistake.

The CLI retains every input line in original order. A missing highlight leaves the decision unresolved. The model cannot release a requirement or update the index. Use independent statements from a single snapshot only. Reordering can change meaning in chronological records.

## Next check

Freeze the selection policy and collect independently written notes before tuning again. Record incorrect highlights, missed positives, unsupported cases, failed calls and latency. A model-selected quote is evidence to inspect. Release status must be checked against the authoritative engineering record.
