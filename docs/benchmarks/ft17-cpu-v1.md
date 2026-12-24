# FT17 | CPU query embedding profile

24 December 2026 · Local development machine · Last reported commit `c3141d4`

**Decision.** Keep the current PyTorch default (eight intra-op threads on this laptop). Four threads are the leading option for a CPU-constrained deployment. Confirm the effect on the full service under load before changing the runtime.

| Intra-op threads | p50 ms | p95 ms | p99 ms | CPU ms/query | Mean CPU cores | Peak process MiB |
|---|---:|---:|---:|---:|---:|---:|
| 8, initial | 16.24 | 20.39 | 24.20 | 130.62 | 8.00 | 754.1 |
| 1 | 36.11 | 40.63 | 48.34 | 36.54 | 1.00 | 762.6 |
| 2 | 33.09 | 36.00 | 40.49 | 62.49 | 1.99 | 754.9 |
| 4 | 20.16 | 21.73 | 22.63 | 77.14 | 4.00 | 762.1 |
| 8, final | 19.55 | 24.26 | 25.87 | 157.27 | 7.98 | 762.3 |

## Interpretation

Four threads reduced accumulated process CPU time per query by 40.9% versus the first default run and 50.9% versus the last. Median wall time increased by 24.1% and 3.1%, respectively. Its p95 fell between the two defaults, and its p99 was the lowest observed. The repeated default p95 itself rose 19.0%. Run order, temperature, clock speed and background load could influence results. No cause was isolated.

CPU time sums work across threads. Eight threads can spend more CPU time while returning an answer sooner. The figures do not measure energy consumption. Peak memory includes the full process lifetime including model load.

## Method and scope

Intel Core i7-11800H, 16 logical CPUs available, PyTorch 2.7.0+cu126, CPU BAAI/bge-small-en-v1.5. Eight inter-op threads throughout. OMP_NUM_THREADS and MKL_NUM_THREADS unset. Fresh process per setting, seven FT17 search prompts encoded individually for warm-up, then 30 shuffled rounds of seven queries. Total 1,050 timed calls. The measured path excludes model load, HTTP, Qdrant, LangGraph and generation.

The minimum cosine similarity to the initial reference was 1.0 at reported precision for each configuration. The comparison covers the seven warm-up vectors per setting. Retrieval ranking and bitwise equality were not tested. This analysis uses the supplied summary and terminal output.

From backend with BGE cached, choose a fresh directory and run

```bash
poetry run python -m evaluation.profile_embeddings --rounds 30 --out /tmp/ft17-cpu-repeat
```
