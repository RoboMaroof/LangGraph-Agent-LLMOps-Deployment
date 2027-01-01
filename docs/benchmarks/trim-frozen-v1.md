# Frozen trim retrieval • 28 December 2026

The primary metric requires every labelled passage in the first three for **both** wordings of a question. A failed parse scores zero. Minimal means all relevant passages precede every irrelevant one for both wordings. The internal order of gold passages does not matter.

| Method | Explicit @3 | Alternate @3 | Both @3 | Both @4 | Minimal |
|---|---:|---:|---:|---:|---:|
| Dense + MiniLM | 14 | 11 | 10 | 11 | 8 |
| Scoped BGE | 18 | 13 | 12 | 14 | 11 |
| Scoped + MiniLM | 19 | 16 | 16 | 18 | 12 |
| Split V2 | 20 | 16 | 16 | 18 | 13 |
| Split V3 | 20 | 19 | 19 | 19 | 19 |

Each column has a denominator of 20. There were 40 prompts, 5 methods and 200 recorded attempts including 4 parse failures. These are paired observations on the same 84 fictional requirements. No exact prompts or full evidence sets repeat across the four earlier fixtures. Individual passages recur. Five methods share a six-candidate budget before deduplication. Scoped BGE preserves embedding order without inference by the cross-encoder. V3 expands the engineering vocabulary used to split queries. Each split gets part of the budget and the ranked lists are interleaved.

V3 recovered H11, H19 and H20 over V2 without losing a previously complete pair. Its alternate prompts triggered 13 splits versus one for V2. H17 failed in all four scoped methods. The parser treated the pronoun I after “rev. a,” as another revision letter. Keep this error in the original study. Any fix belongs to a separately versioned application and requires new evaluation cases.

This is evidence retrieval only. The study does not score final answers, direction, unsupported questions, latency or cross-corpus generalisation. Use Split V3 as a candidate for an isolated integration trial. Avoid tuning release criteria on this set.

## Reproduction

Run from backend. The first two commands require no model download. The optional third uses cached BGE and MiniLM with four Torch threads and requires a new output filename.

    K="$HOME/LangGraph-Experiments/scope28"
    poetry run python -m pytest -q tests/test_trim_frozen.py
    poetry run python -m evaluation.trim_frozen --verify "$K/scope-holdout-01.json"
    poetry run python -m evaluation.trim_frozen --out "$K/scope-reproduction.json"

The verifier checks fixture identity, model names, request counts, scope, parse status, ranking structure and summary metrics. It cannot attest to model execution. origin.txt records the original external scripts' hashes. This package consolidates those scripts with explicit parser injection. Synthetic output parity was checked. Original report SHA-256 is 4d99355cacd55059e77e64a224c54a6227653df76c4c3519a40ceac057a5bc3a.
