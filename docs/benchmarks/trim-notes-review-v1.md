# Two live centre-gap checks and a proposed review screen

25 December 2026 · Fictional engineering notes · Local Qwen2.5 3B Instruct

The CLI ran the same statements twice, rotating their order by one place.
The numbers below refer to the original source lines. Zero means no selection.

| CLI example | Original | Rotated | Highlight | Two call times |
| --- | ---: | ---: | --- | --- |
| Drawing and observations | 2 | 0 | None | 4173.30 and 209.10 ms |
| Competing requirements | 0 | 1 | None | 232.79 and 213.27 ms |

The first example missed a useful suggestion. In the second, reordering exposed
a potentially misleading selection. Both went to human review because the
passes disagreed. Neither result establishes that the model detected a conflict.
The first call may include loading. Four timings cannot establish steady-state latency.

## Separate API policy

POST /review-notes takes a JSON object with a lines array of 2–12 independent
statements, each up to 300 characters. Use one assembly and one snapshot.
Do not rotate a chronology. The CLI remains available as the unchanged control.

The API graph screens for release or requirement wording on at least two
different lines. It records those line numbers and skips inference if triggered.
This deliberately includes duplicate claims and some negated statements.
It can miss paraphrases or competing values within one line. It cannot assign
authority, detect all conflicts or approve a dimension.

Otherwise the original two-pass rule applies. A matching nonzero source
produces a verbatim suggestion. Disagreement and two abstentions give no
suggestion. A failed inference gives HTTP 503 and no suggestion. Invalid input
returns 422. Every completed review requires a person to verify the record.
No review enters the FT17 index. The existing API still loads its FT17 store at
startup. Review requests do not acquire the FT17 search lock.

## Local acceptance

Run the API and select Review notes in Streamlit. Competing requirements
should show both lines, multiple_claims, no checks and no candidate.
Drawing and observations should show two checks when Ollama is available.
Record the actual choices. The live model can vary. Switch to Check
specifications and verify the Base A to B comparison still returns +1.0 mm.
Use fresh, independently labelled scenarios before estimating precision or coverage.
