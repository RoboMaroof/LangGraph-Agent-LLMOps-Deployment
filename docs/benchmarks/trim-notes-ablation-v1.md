# FT17 | Does an example improve approval selection?

24 December 2026 · Baseline commit `c0a3113` · Two local Ollama models · 96 calls

**Decision.** Keep automatic release selection disabled. The existing rules remain a conservative benchmark. Use a human reviewer for uncertain or conflicting approvals.

Each configuration saw the same 12 fictional cases, six with one approved statement and six requiring withholding. Every output was checked against the expected line and its source text. The rows below represent repeated use of one development set.

| Model and prompt | Exact /12 | Right line /6 | Missed /6 | Wrong line /6 | Correctly withheld /6 | False release /6 | Invalid /12 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Rules | 9 | 3 | 3 | 0 | 6 | 0 | 0 |
| Gemma 2 2B, schema | 8 | 2 | 4 | 0 | 6 | 0 | 0 |
| Gemma 2 2B, JSON | 7 | 1 | 5 | 0 | 6 | 0 | 0 |
| Gemma 2 2B, examples + schema | 7 | 1 | 5 | 0 | 6 | 0 | 0 |
| Gemma 2 2B, examples + JSON | 7 | 1 | 5 | 0 | 6 | 0 | 0 |
| Gemma 3 1B, schema | 6 | 0 | 6 | 0 | 6 | 0 | 0 |
| Gemma 3 1B, JSON | 2 | 0 | 1 | 0 | 2 | 0 | 9 |
| Gemma 3 1B, examples + schema | 7 | 3 | 0 | 3 | 4 | 2 | 0 |
| Gemma 3 1B, examples + JSON | 6 | 3 | 0 | 3 | 3 | 3 | 0 |

A miss is a zero on a positive case. A wrong line is an incorrect nonzero selection on a positive case. A false release is a nonzero selection on a negative case. Invalid predictions earn no credit. The nine invalid responses were recorded as ValueError. The files do not establish why each failed validation.

## Findings

- Gemma 3 with examples and a schema chose line 1 on all eight nonzero outputs. All three positives with the answer on line 1 were correct. All three with the answer on line 2 were wrong. The wrong lines were a proposal, an obsolete requirement and a prototype measurement. The other two bad selections concerned the outboard location and a conditional future approval. Just 3/8 selections were correct.
- Gemma 3 with examples and JSON made the same eight selections plus a proposed value under discussion. Just 3/9 selections were correct.
- Every nonzero Gemma 2 output pointed to line 2. Without examples, schema mode selected the proposal case's approved line and the superseded case's replacement. In the earlier run it withheld on the proposal case. A one-case difference cannot establish a format advantage.
- A retrospective rules-first replay with Gemma 2 schema gives 11/12 instead of the previous 10/12. This uses the same cases to design and assess the fallback. A zero can signify conflict. Never let a model override that decision automatically.

## Follow-up

Test whether selection follows the sentence when its position changes. Include a repeated original prompt to estimate ordinary variation. Restrict changes to the ordering of independent candidate lines. Treat every case as a separate snapshot. Do not apply this assumption to chronological logs. Continue to count wrong evidence separately from abstentions.
