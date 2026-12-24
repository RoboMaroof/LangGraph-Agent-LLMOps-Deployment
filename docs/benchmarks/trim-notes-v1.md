# Selecting approved engineering requirements from notes

24 December 2026 · FT17 development experiment · Last confirmed commit `5c4809e`

**Decision.** Keep the models out of automatic approval decisions. Evaluate prompt and output constraints before considering a human-review feature. Even the rules are a development baseline, not a release authority.

Each of twelve fictional cases contains numbered notes. A single approved centre gap exists in six cases. The remaining six require withholding. The model returns a line number or zero. Python copies the source text. A valid number can still refer to an inappropriate line.

| Selector | Exact / 12 | Correct released line / 6 | Correct withholding / 6 | Withheld on released cases | Invalid |
|---|---:|---:|---:|---:|---:|
| Always withhold | 6 | 0 | 6 | 6 | 0 |
| Keyword rules | 9 | 3 | 6 | 3 | 0 |
| Gemma 2 2B | 7 | 1 | 6 | 5 | 0 |
| Gemma 3 1B | 6 | 0 | 6 | 6 | 0 |
| Rules then Gemma 2, retrospective replay | 10 | 4 | 6 | 2 | 0 |

Every observed model miss was an abstention. Gemma 2 selected only line 2 of the superseded case, which states that engineering issued a 4.0 mm gap for series production. The three rule hits were direct, mixed and approved. The replay uses the saved Gemma 2 prediction whenever rules return zero. It missed proposal and synonym. This is a post-hoc result on the same cases. In particular, zero can indicate conflicting approvals. Do not let a fallback override conflicts.

The first calls took 3,061.04 ms and 9,420.30 ms for Gemma 2 and Gemma 3 respectively. Median request times for the remaining eleven calls were 338.43 and 314.55 ms. Load time was not recorded separately. No speed conclusion follows from a single pass.

## Follow-up

Run evaluation.trim_notes_ablation on both models. It reuses the original validator, changes the prompt and output mode independently and retains the original questions. Check invalid responses, wrong selections and false approvals separately. Use an independently authored set before making deployment claims. No false approvals on six negatives gives limited evidence about risk on unfamiliar notes.
