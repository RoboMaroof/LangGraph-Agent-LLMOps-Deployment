# FT17 | Conditional lock bypass

24 December 2026 · Service branch feature/local-runtime · Benchmark commit 22cfd24 plus experimental patch

**Decision: keep the bypass opt-in.** All five provisional targets passed once. Clarification and review became much faster with four clients, while the majority of requests became slower. The default remains engineering.api:app.

## Paired observations

Each run used 500 measured loopback requests per level, 50 repetitions of the same ten FT17 cases. Each level included 150 requests without retrieval and 350 with retrieval. Warm-ups were excluded. Latencies below use nearest-rank client p95 in milliseconds. A is the original lock and B bypasses it on routes without retrieval.

| Clients | No retrieval A → B | Retrieval A → B | Overall A → B | Passed/s A → B |
|---:|---:|---:|---:|---:|
| 1 | 5.86 → 6.15 | 35.30 → 34.84 | 34.41 → 34.28 | 47.74 → 45.94 |
| 2 | 37.33 → 8.47 | 71.41 → 75.10 | 69.77 → 73.03 | 43.48 → 42.53 |
| 4 | 107.44 → 7.95 | 134.58 → 145.78 | 132.33 → 143.01 | 42.28 → 42.23 |

Both configurations passed 1,500/1,500 regression checks with identical submitted case order. The 3,060 records including warm-ups had unique trace IDs. The client reports record checks and timing, without raw response bodies. No-search lock wait is set to zero by design on the bypass path.

## What changed at four clients

- The 150 no-search requests saved 74.28 ms each on average (80.24 → 5.97 ms). Their p95 fell 92.6%.
- The 350 retrieval requests took 31.86 ms longer on average (100.01 → 131.88 ms). Their mean lock wait increased from 57.75 to 90.75 ms while mean graph execution rose from 32.64 to 33.61 ms.
- Weighted across the workload, mean latency barely changed (94.08 → 94.10 ms). Median latency rose from 98.01 to 127.33 ms. Requests above 100 ms rose from 213/500 to 348/500. This last threshold is a retrospective diagnostic.
- In a closed-loop test each free client starts another request. Earlier completion of cheap requests can put more searches in the lock queue. This is consistent with the timings. The benchmark does not record queue depth or isolate background CPU effects.

## Provisional acceptance checks

| Criterion | Observed | Result |
|---|---:|---|
| Regression pass rate 100% | 100% | Pass |
| Four-client no-search p95 below 30 ms | 7.95 ms | Pass |
| No-search lock wait zero | 0 ms | Pass |
| Four-client throughput at least 40/s | 42.23/s | Pass |
| Four-client retrieval p95 at most 148 ms | 145.78 ms | Pass |

The final criterion has just 2.22 ms of margin. The targets did not constrain overall p95. Recheck the deployment decision using repeated runs and the intended traffic mix. These results describe deterministic engineering answers on a six-requirement local fixture. They do not measure LLM inference or generalisation.

## Replication

Stop the existing service to release the embedded store. From backend, run the following with a fresh directory. The runner starts one local server at a time on port 8017, checks the mode, warms up, then measures four clients in A/B/B/A order. It reports all runs separately and stops its own servers.

```bash
poetry run python -m evaluation.repeat_locks --out ~/LangGraph-Experiments/benchmarks/ft17-abba-v1
```
