# Trim retrieval on CPU • 28 December 2026

Use fixed six as the next validation baseline. Compare four and five returned passages on unseen questions before changing any application defaults.

## Study design

BGE-small-en-v1.5 ranks 84 fictional requirements by cosine similarity. MiniLM-L6-v2 (MS MARCO cross-encoder) reorders the first k candidates. A rule using question text chooses five or six for the adaptive policy. It was developed on these questions. Ten single-source and ten multi-source queries were scored. Five unsupported prompts were excluded. No generator, HTTP service, startup time or abstention policy was tested.

BGE alone achieved 6/10 single-source Hit@1, 16/20 Complete@3 and 18/20 Complete@5. Reranking five improved these to 10/10, 17/20 and 18/20. The required passages for R14 and R18 were at original rank six. The candidate-depth replay led to a live three-policy comparison. We rotated execution order within each question over three shuffled rounds. Each cell has 60 warm timings. The thread settings were separate sequential runs.

| Torch threads | Policy | Pairs per round | Median ms | P95 ms | Median process CPU ms |
|---:|---|---:|---:|---:|---:|
| 8 | Fixed 6 | 120 | 245.33 | 339.80 | 1052.72 |
| 8 | Adaptive 5/6 | 110 | 243.84 | 318.24 | 1027.76 |
| 8 | Fixed 10 | 200 | 330.60 | 394.89 | 1376.00 |
| 4 | Fixed 6 | 120 | 268.66 | 326.65 | 570.53 |
| 4 | Adaptive 5/6 | 110 | 260.46 | 327.02 | 545.90 |
| 4 | Fixed 10 | 200 | 334.26 | 390.17 | 704.07 |

Wall time covers routing, embedding, search and reranking. P95 uses nearest rank. Process CPU time accumulates across threads. One-minute system load ranged from 16.02 to 22.61 in snapshots. Thread count, background load and run order may all affect the times. No energy measurements were taken.

## Evidence and decision

Every live configuration achieved 10/10 single Hit@1, 17/20 Complete@3 and 20/20 Complete@5. Post hoc Complete@4 was 20/20 as well. R14 missed Base while retrieving Sport across revisions. R18 missed the centre while retrieving outboard values across revisions. R20 put the Sport B gloss ahead of the required Base A gloss. Fixed six placed the last required passage fourth on all three. Preserve scope in the next evaluation and check downstream answer correctness with additional context.

Fixed six was faster than ten in 115 of 120 matched requests. Adaptive saved 10 pairs per round versus fixed six. Median paired adaptive minus fixed-six differences were −6.27 ms at eight threads and −6.32 ms at four. For multi-source cases both policies scored six pairs, yet the same comparison gave −8.82 and +0.59 ms. Repeat on new wording with balanced thread order before attributing a speedup to routing.

## Reproduce from backend

Use Python 3.10 and the backend environment. The verifier and tests need no model downloads. Use the original five-file archive for verification. Keep local reports outside Git.

```bash
K="$HOME/LangGraph-Experiments/parallel28"
poetry run python -m pytest -q tests/test_trim_cpu.py
poetry run python -m evaluation.trim_cpu.verify "$K/trim-retrieval-results-v1.zip"
```

To repeat the live study with both models cached, use a fresh output directory. Keep the archive filenames below for the three-round verifier.

```bash
D=$(mktemp -d)
B="$D/trim-cpu-01.json"
S="$D/trim-depth-01.json"
poetry run python -m evaluation.trim_cpu.check --out "$B"
poetry run python -m evaluation.trim_cpu.trim_depth "$B" --out "$S"
poetry run python -m evaluation.trim_cpu.trim_policy "$B" "$S" --out "$D/trim-policy-01.json"
for t in 8 4
do
  poetry run python -m evaluation.trim_cpu.trim_live "$B" --threads "$t" --out "$D/trim-live-${t}t-01.json"
done
zip -j "$D/results.zip" "$D"/*.json
poetry run python -m evaluation.trim_cpu.verify "$D/results.zip"
```
